"""Numbered snapshots of a form response's answers, one per submission that
changed them."""
from app import db
from app.forms.models import FormResponseVersion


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
