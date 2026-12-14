"""Numbered snapshots of a form response's answers, one per submission that
changed them.

A snapshot is a list of {"question_id", "value"}: the two fields of an answer
in the API's response format that say what was answered, so a stored version
is displayed by the code that displays a response's current answers.

Two submissions differ when their snapshots do. Whitespace around an answer
and the order of the choices in a multi-choice answer make no difference.
Everything else does, including a file uploaded again: each upload is stored
under a new id, even when the file is identical.

Removing a question from a form doesn't touch the versions that answered it.
The versions endpoint sends those questions along (see removed_questions) so
the answer can still be shown, marked as removed.
"""
from app import db
from app.forms.models import (
    FormQuestion, FormQuestionTranslation, FormResponseVersion,
    MULTI_CHOICE_QUESTION_TYPES, MULTI_VALUE_SEPARATOR
)
from app.outcome.repository import OutcomeRepository


def snapshot_answers(response):
    """The response's non-blank active answers as JSON-serialisable data.

    Blank answers are left out so that a cleared field and a field that was
    never touched compare as equal. The order is stable so that two snapshots
    of the same answers are equal.
    """
    answers = [a for a in response.answers if a.is_active and not a.is_blank()]
    # An answer added in this session has no id until it is flushed.
    answers.sort(key=lambda a: (a.question_id, a.id or 0))
    return [{'question_id': a.question_id, 'value': a.value} for a in answers]


def _comparable(answers, question_types):
    """`answers` (a snapshot) without the differences that don't count."""
    comparable = []
    for answer in answers:
        value = answer['value']
        if isinstance(value, str):
            value = value.strip()
            if question_types.get(answer['question_id']) in MULTI_CHOICE_QUESTION_TYPES:
                value = sorted(choice.strip() for choice in value.split(MULTI_VALUE_SEPARATOR))
        comparable.append((answer['question_id'], value))
    return comparable


def same_answers(response, stored, current):
    """Whether the snapshots `stored` and `current` of `response` hold the
    same answers."""
    question_types = {question.id: question.type for question in response.form.questions}
    return _comparable(stored, question_types) == _comparable(current, question_types)


def removed_questions(response):
    """The questions answered in `response`'s versions that its form no longer
    has, by id. Each is a question as the form structure gives it, cut down to
    what displaying its answer needs."""
    answered = {answer['question_id'] for version in response.versions for answer in version.answers}
    if not answered:
        return {}
    questions = (db.session.query(FormQuestion)
                 .filter(FormQuestion.id.in_(answered), FormQuestion.is_active == False)  # noqa: E712
                 .all())
    if not questions:
        return {}
    removed = {question.id: {'id': question.id, 'type': question.type, 'is_active': False,
                             'headline': {}, 'options': {}}
               for question in questions}
    translations = (db.session.query(FormQuestionTranslation)
                    .filter(FormQuestionTranslation.form_question_id.in_(removed))
                    .all())
    for translation in translations:
        removed[translation.form_question_id]['headline'][translation.language] = translation.headline
        removed[translation.form_question_id]['options'][translation.language] = translation.options
    return removed


def serialize_version(version, removed=None):
    removed = removed or {}
    return {
        'version': version.version,
        'submitted_timestamp': version.submitted_timestamp.isoformat(),
        'answers': version.answers,
        'removed_questions': [removed[answer['question_id']] for answer in version.answers
                              if answer['question_id'] in removed],
    }


def latest_version(response_id):
    return (db.session.query(FormResponseVersion)
            .filter_by(form_response_id=response_id)
            .order_by(FormResponseVersion.version.desc())
            .first())


def record_version(response, submitted_timestamp):
    """Store a new version of `response` if its answers differ from the latest
    stored one. Returns the new FormResponseVersion, or None when nothing
    changed. The caller commits.
    """
    answers = snapshot_answers(response)
    latest = latest_version(response.id)
    if latest is not None and same_answers(response, latest.answers, answers):
        return None

    number = (latest.version if latest else 0) + 1
    version = FormResponseVersion(response.id, number, submitted_timestamp, answers)
    db.session.add(version)
    response.version = number
    return version


def is_repeat_submission(response):
    """Whether submitting `response` again would change nothing: it is already
    submitted (not withdrawn or un-submitted), its answers match its latest
    version, and no decision has been made on it since that submission.

    That is a double click or a retried request, so the submit endpoint stores
    nothing and emails nobody. An unchanged resubmit after a decision (say, a
    revision requested and the author sends the paper back as it is) is not a
    repeat: the editor needs to hear about it.
    """
    if not response.is_submitted or response.is_withdrawn:
        return False
    latest = latest_version(response.id)
    if latest is None or not same_answers(response, latest.answers, snapshot_answers(response)):
        return False
    decision = OutcomeRepository.get_latest_for_response(response.id)
    if (decision is not None and response.submitted_timestamp is not None
            and decision.timestamp >= response.submitted_timestamp):
        return False
    return True
