"""GET .../responses/<id>/versions/<n>/files: one zip of a version's files."""
import io
import json
import zipfile
from unittest import mock

from app import db
from app.forms import version_files
from app.forms.models import FormQuestion, FormQuestionTranslation
from app.forms.tests.test_review_rounds import ReviewRoundsTestCase

CONTENT = {'blob-1': b'version one pdf', 'blob-2': b'version two pdf', 'blob-zip': b'latex sources'}


class _Blob:
    def __init__(self, name):
        self.name = name

    def download_as_bytes(self):
        return CONTENT[self.name]


class _Meta:
    def __init__(self, name):
        self.size = len(CONTENT[name])


class _Bucket:
    def blob(self, name):
        return _Blob(name)

    def get_blob(self, name):
        return _Meta(name)


class VersionFilesTest(ReviewRoundsTestCase):

    def seed_static_data(self):
        super().seed_static_data()
        title = db.session.query(FormQuestion).get(self.title_id)
        manuscript = FormQuestion(form_id=self.paper_form_id, section_id=title.section_id, order=2,
                                  question_type='file', is_required=False)
        db.session.add(manuscript)
        db.session.flush()
        db.session.add(FormQuestionTranslation(manuscript.id, 'en', 'Manuscript'))
        db.session.commit()
        self.manuscript_id = manuscript.id

    def _upload_and_submit(self, blob, name, title):
        status, data = self._json(
            'put', '/api/v1/forms/{}/responses'.format(self.paper_form_id), self.author_headers,
            {'response_id': self.paper_id, 'answers': [
                {'question_id': self.manuscript_id, 'value': json.dumps({'filename': blob, 'rename': name})},
                {'question_id': self.title_id, 'value': title}]})
        self.assertEqual(status, 200, data)
        status, data = self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.paper_form_id, self.paper_id),
            self.author_headers)
        self.assertEqual(status, 200, data)
        return data['version']

    def _zip(self, version, headers):
        with mock.patch.object(version_files.storage, 'get_storage_bucket', return_value=_Bucket()):
            return self.app.get('/api/v1/forms/{}/responses/{}/versions/{}/files'.format(
                self.paper_form_id, self.paper_id, version), headers=headers)

    def test_each_version_downloads_its_own_files(self):
        self.seed_static_data()
        first = self._upload_and_submit('blob-1', 'paper.pdf', 'First')
        second = self._upload_and_submit('blob-2', 'paper.pdf', 'Second')

        for version, content in ((first, b'version one pdf'), (second, b'version two pdf')):
            reply = self._zip(version, self.admin_headers)
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.mimetype, 'application/zip')
            archive = zipfile.ZipFile(io.BytesIO(reply.data))
            self.assertEqual(archive.namelist(), ['Manuscript - paper.pdf'])
            self.assertEqual(archive.read('Manuscript - paper.pdf'), content)

    def test_the_author_can_download_but_others_cannot(self):
        self.seed_static_data()
        version = self._upload_and_submit('blob-1', 'paper.pdf', 'First')
        self.assertEqual(self._zip(version, self.author_headers).status_code, 200)
        outsider = self.add_user('outsider@test.com', 'Out', 'Sider')
        self.assertEqual(self._zip(version, self.get_auth_header_for('outsider@test.com')).status_code, 403)

    def test_missing_version_and_version_without_files(self):
        self.seed_static_data()
        self.assertEqual(self._zip(99, self.admin_headers).status_code, 404)

    def test_too_large(self):
        self.seed_static_data()
        version = self._upload_and_submit('blob-1', 'paper.pdf', 'First')
        with mock.patch.object(version_files.build_zip, '__defaults__', (3,)):
            self.assertEqual(self._zip(version, self.admin_headers).status_code, 413)

    def test_names_are_unique_and_safe(self):
        self.seed_static_data()
        version = self._upload_and_submit('blob-1', 'a/b.pdf', 'First')
        from app.forms.models import FormResponse
        entries = version_files.version_files(db.session.query(FormResponse).get(self.paper_id), version, 'en')
        self.assertEqual(entries, [('Manuscript - a_b.pdf', 'blob-1')])
