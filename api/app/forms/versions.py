"""Numbered snapshots of a form response's answers, one per submission that
changed them."""
from app import db
from app.forms.models import FormResponseVersion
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


def serialize_version(version):
    return {
        'version': version.version,
        'submitted_timestamp': version.submitted_timestamp.isoformat(),
        'answers': version.answers,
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
    if latest is not None and latest.answers == answers:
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
    if latest is None or latest.answers != snapshot_answers(response):
        return False
    decision = OutcomeRepository.get_latest_for_response(response.id)
    if (decision is not None and response.submitted_timestamp is not None
            and decision.timestamp >= response.submitted_timestamp):
        return False
    return True
