"""Review rounds.

Every review records the version of the application it covers. With a review
form's `review_each_version` setting on, each stored version of an application
gets its own round: assignment, queues and counts look only at reviews of the
application's current version, and a reviewer reads the answers of the version
they were assigned. Reviews of earlier versions are kept as history.
"""
from sqlalchemy.orm import aliased

from app import db
from app.forms.decision_options import final_statuses
from app.forms.models import FormResponse, FormResponseVersion
from app.forms.system import review_setting
from app.outcome.models import Outcome

SETTING = 'review_each_version'


def rounds_enabled(review_form):
    return bool(review_form is not None and review_setting(review_form, SETTING))


def new_review(review_form, reviewer_id, application, language='en'):
    """An unfilled review of `application`, covering its current version. The
    caller adds it to the session and commits."""
    return FormResponse(
        form_id=review_form.id,
        user_id=reviewer_id,
        language=language,
        linked_response_id=application.id,
        linked_response_version=application.version,
    )


def covers_version(version):
    """Condition on a review row: it covers `version` of its application. A
    review with no recorded version counts as covering the current one."""
    return db.func.coalesce(FormResponse.linked_response_version, version) == version


def is_current(review, application):
    """Whether `review` covers the current version of `application`."""
    if application is None or review.linked_response_version is None:
        return True
    return review.linked_response_version == application.version


def current_round(query, review_form, application=None):
    """`query` over reviews of `review_form`, limited to each application's
    current version when rounds are on. Pass `application` when the query is
    already joined to an alias of the reviewed application."""
    if not rounds_enabled(review_form):
        return query
    if application is None:
        application = aliased(FormResponse)
        query = query.join(application, application.id == FormResponse.linked_response_id)
    return query.filter(covers_version(application.version))


def closed_application_ids(review_form):
    """With rounds on, the applications of `review_form` whose decision (the
    newest outcome linked to them) is one their form marks final. They leave
    the review queues and counts. Empty when rounds are off."""
    if not rounds_enabled(review_form) or not review_form.linked_form_id:
        return set()
    final = final_statuses(review_form.linked_form)
    if not final:
        return set()
    rows = (db.session.query(Outcome.form_response_id, Outcome.status)
            .join(FormResponse, FormResponse.id == Outcome.form_response_id)
            .filter(FormResponse.form_id == review_form.linked_form_id)
            .order_by(Outcome.form_response_id, Outcome.timestamp, Outcome.id)
            .all())
    decisions = {}
    for response_id, status in rows:
        decisions[response_id] = status
    return {response_id for response_id, status in decisions.items() if status.name in final}


def without_closed(query, review_form, application):
    """`query`, already joined to the alias `application`, without the
    applications closed by their decision (see closed_application_ids)."""
    closed = closed_application_ids(review_form)
    return query.filter(~application.id.in_(closed)) if closed else query


def reviewed_answers(review):
    """The application answers `review` covers, as {question_id: value}, when
    rounds are on and that version is stored. None means the live answers."""
    if not rounds_enabled(review.form) or not review.linked_response_version:
        return None
    version = db.session.query(FormResponseVersion).filter_by(
        form_response_id=review.linked_response_id,
        version=review.linked_response_version,
    ).first()
    if version is None:
        return None
    return {answer['question_id']: answer['value'] for answer in version.answers}
