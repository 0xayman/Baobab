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


def validate_question_settings(settings):
    """An error message if visible_to_applicant in a question's `settings` is
    malformed, else None."""
    if not isinstance(settings, dict) or settings.get(SETTING) is None:
        return None
    if not isinstance(settings[SETTING], bool):
        return 'settings.{} must be true or false'.format(SETTING)
    return None


def decided_versions(paper):
    """The versions of `paper` that have a decision (anything but REVIEW)."""
    rows = (db.session.query(Outcome.form_response_version)
            .filter(Outcome.form_response_id == paper.id, Outcome.status != Status.REVIEW)
            .distinct().all())
    return {version for (version,) in rows if version is not None}


def _shared_answers(review, language):
    answers = _active_answers(review)
    result = []
    for section in review.form.sections:
        if not section.is_active:
            continue
        for question in section.questions:
            if (not question.is_active or question.type in DISPLAY_ONLY_QUESTION_TYPES
                    or not (question.settings or {}).get(SETTING)):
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
        shared = []
        for review in reviews:
            # A review with no recorded version covers the paper's current one.
            covered = review.linked_response_version or paper.version
            if covered != version:
                continue
            answers = _shared_answers(review, language)
            if answers:
                shared.append({'reviewer': len(shared) + 1, 'answers': answers})
        if shared:
            result.append({'version': version, 'reviews': shared})
    return result
