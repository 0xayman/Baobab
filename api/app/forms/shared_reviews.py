"""Review answers shared with the author: review questions marked
visible_to_applicant, from submitted reviews of a version of the paper that
has a decision. Reviewers are numbered, never named, and scores are left out."""
from app import db
from app.forms import system as form_system
from app.forms.lifecycle import display_value
from app.forms.models import DISPLAY_ONLY_QUESTION_TYPES, FormResponse, answer_is_blank
from app.forms.review_serializers import _active_answers
from app.outcome.models import Outcome, Status
from app.utils.language import translation_for

SETTING = 'visible_to_applicant'

# Score questions are never shared, so scores can't reach authors.
SCORE_TYPES = ('numeric', 'radio')


def _is_score(question_type, settings):
    return question_type in SCORE_TYPES or 'weight' in (settings or {})


def validate_question_settings(question_type, settings):
    """An error message if a question's `settings` are malformed or share a
    score question with authors, else None."""
    if settings is None:
        return None
    if not isinstance(settings, dict):
        return 'Question settings must be an object'
    if settings.get(SETTING) is None:
        return None
    if not isinstance(settings[SETTING], bool):
        return 'settings.{} must be true or false'.format(SETTING)
    if settings[SETTING] and _is_score(question_type, settings):
        return 'Score questions cannot be shared with applicants'
    return None


def decided_versions(paper):
    """The versions of `paper` whose newest decision is a decision (not REVIEW)."""
    rows = (db.session.query(Outcome.form_response_version, Outcome.status)
            .filter(Outcome.form_response_id == paper.id, Outcome.form_response_version != None)  # noqa: E711
            .order_by(Outcome.timestamp, Outcome.id)
            .all())
    latest = {}
    for version, status in rows:
        latest[version] = status
    return {version for version, status in latest.items() if status != Status.REVIEW}


def _shared_answers(review, language):
    answers = _active_answers(review)
    result = []
    for section in review.form.sections:
        if not section.is_active:
            continue
        for question in section.questions:
            settings = question.settings if isinstance(question.settings, dict) else {}
            if (not question.is_active or question.type in DISPLAY_ONLY_QUESTION_TYPES
                    or not settings.get(SETTING) or _is_score(question.type, settings)):
                continue
            answer = answers.get(question.id)
            if answer is None or answer_is_blank(question.type, answer.value):
                continue
            translation = translation_for(question, language)
            if translation is None:
                continue
            result.append({
                'question_id': question.id,
                'headline': translation.headline,
                'type': question.type,
                'value': answer.value,
                'display_value': display_value(question, translation, answer.value),
            })
    return result


def shared_review_answers(paper, language):
    """[{'version', 'reviews': [{'reviewer': 'Reviewer 1', 'answers': [...]}]}]
    for each decided version of `paper`, oldest first. Reviews with nothing
    shared are left out."""
    versions = decided_versions(paper)
    if not versions:
        return []
    review_form_ids = [f.id for f in form_system.get_review_forms(paper.form.event_id)]
    reviews = (db.session.query(FormResponse)
               .filter(FormResponse.form_id.in_(review_form_ids or [-1]),
                       FormResponse.linked_response_id == paper.id,
                       FormResponse.is_submitted == True,  # noqa: E712
                       FormResponse.is_withdrawn == False)  # noqa: E712
               .order_by(FormResponse.id)
               .all())
    result = []
    for version in sorted(versions):
        # A review with no recorded version covers the paper's current one.
        # Reviewers are numbered over every submitted review of the version,
        # so a review with nothing shared doesn't renumber the others.
        of_version = [r for r in reviews if (r.linked_response_version or paper.version) == version]
        shared = []
        for number, review in enumerate(of_version, start=1):
            answers = _shared_answers(review, language)
            if answers:
                shared.append({'reviewer': number, 'answers': answers})
        if shared:
            result.append({'version': version, 'reviews': shared})
    return result
