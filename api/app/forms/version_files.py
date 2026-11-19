"""One zip of the files in a stored version of a form response, so an editor
can download any version's files - the latest included - in one go."""
import io
import json
import re
import zipfile

from app.forms.models import FormResponseVersion
from app.utils import storage
from app.utils.language import translation_for

FILE_TYPES = ('file', 'multi-file')

# App Engine refuses responses over 32 MB, so a bigger zip would fail anyway.
MAX_ZIP_BYTES = 30 * 1024 * 1024


class TooLarge(Exception):
    pass


def _files_in(value):
    """(stored file id, original name) for each file in an answer value."""
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return [(value, None)] if value else []
    items = parsed if isinstance(parsed, list) else [parsed]
    files = []
    for item in items:
        if isinstance(item, dict):
            file_id = item.get('filename') or item.get('file')
            if file_id:
                files.append((file_id, item.get('rename')))
        elif item:
            files.append((item, None))
    return files


def _safe(text):
    return re.sub(r'[\\/:*?"<>|\r\n]+', '_', str(text)).strip() or 'file'


def version_files(response, version_number, language):
    """[(name in the zip, stored file id)] for the files in `response`'s
    version `version_number`, or None when there is no such version."""
    version = (FormResponseVersion.query
               .filter_by(form_response_id=response.id, version=version_number).first())
    if version is None:
        return None
    questions = {q.id: q for q in response.form.questions if q.type in FILE_TYPES}
    entries, used = [], set()
    for stored in version.answers:
        question = questions.get(stored['question_id'])
        if question is None:
            continue
        translation = translation_for(question, language)
        label = _safe(translation.headline if translation and translation.headline else 'Question {}'.format(question.id))
        for file_id, original in _files_in(stored['value']):
            name = '{} - {}'.format(label, _safe(original or file_id))
            stem, dot, extension = name.rpartition('.')
            candidate, n = name, 2
            while candidate in used:
                candidate = '{} ({}){}{}'.format(stem if dot else name, n, dot, extension if dot else '')
                n += 1
            used.add(candidate)
            entries.append((candidate, file_id))
    return entries


def build_zip(entries, max_bytes=MAX_ZIP_BYTES):
    """The zip as bytes. Raises TooLarge once the files pass max_bytes."""
    bucket = storage.get_storage_bucket()
    buffer, total = io.BytesIO(), 0
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, file_id in entries:
            data = bucket.blob(file_id).download_as_bytes()
            total += len(data)
            if total > max_bytes:
                raise TooLarge()
            archive.writestr(name, data)
    return buffer.getvalue()
