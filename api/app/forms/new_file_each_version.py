"""The new_file_each_version question setting, for file and multi-file
questions: once a decision has been made on a submitted response, submitting
it again needs a file that wasn't in its latest version (say, the revised
manuscript after a revision is requested). Without
it, the file kept from the earlier version would satisfy a required question."""
import json

from app.forms.versions import latest_version
from app.outcome.repository import OutcomeRepository

SETTING = 'new_file_each_version'
FILE_TYPES = ('file', 'multi-file')


def validate_question_settings(settings):
    """An error message if new_file_each_version in a question's `settings` is
    malformed, else None."""
    if not isinstance(settings, dict) or settings.get(SETTING) is None:
        return None
    if not isinstance(settings[SETTING], bool):
        return 'settings.{} must be true or false'.format(SETTING)
    return None


def applies(question):
    settings = question.settings if isinstance(question.settings, dict) else {}
    return question.type in FILE_TYPES and bool(settings.get(SETTING))


def file_ids(value):
    """The stored file ids in a file or multi-file answer."""
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return {value} if value else set()
    items = parsed if isinstance(parsed, list) else [parsed]
    return {(item.get('filename') or item.get('file')) if isinstance(item, dict) else item
            for item in items if item} - {None, ''}


def needs_new_file(answer, response):
    """Whether `answer` still holds only files from the response's latest
    submitted version, although its question asks for a new one each time a
    decision sends the response back (a resubmission after a withdrawal or an
    admin's un-submit, with no decision since, may keep its files)."""
    if not response.version or not applies(answer.question) or answer.is_blank():
        return False
    decision = OutcomeRepository.get_latest_for_response(response.id)
    if (decision is None or response.submitted_timestamp is None
            or decision.timestamp < response.submitted_timestamp):
        return False
    latest = latest_version(response.id)
    if latest is None:
        return False
    previous = set()
    for stored in latest.answers:
        if stored['question_id'] == answer.question_id:
            previous |= file_ids(stored['value'])
    return bool(previous) and file_ids(answer.value) <= previous
