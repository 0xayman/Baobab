"""File questions marked new_file_each_version: a resubmission needs a file
that wasn't in the latest version."""
import json

from app import db
from app.forms.models import FormQuestion, FormQuestionTranslation, ValidationError
from app.forms.new_file_each_version import file_ids, validate_question_settings
from datetime import timedelta

from app.forms.models import FormResponse
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase


class NewFileEachVersionTest(PaperDecisionTestCase):

    def seed_static_data(self):
        super().seed_static_data()
        title = db.session.query(FormQuestion).get(self.title_id)
        manuscript = FormQuestion(form_id=self.paper_form_id, section_id=title.section_id, order=2,
                                  question_type='file', is_required=True,
                                  settings={'new_file_each_version': True})
        db.session.add(manuscript)
        db.session.flush()
        db.session.add(FormQuestionTranslation(manuscript.id, 'en', 'Manuscript'))
        db.session.commit()
        self.manuscript_id = manuscript.id

    def _upload(self, blob, name='paper.pdf'):
        status, data = self._json(
            'put', '/api/v1/forms/{}/responses'.format(self.paper_form_id), self.author_headers,
            {'response_id': self.paper_id, 'answers': [
                {'question_id': self.manuscript_id, 'value': json.dumps({'filename': blob, 'rename': name})}]})
        self.assertEqual(status, 200, data)

    def _submit(self):
        return self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.paper_form_id, self.paper_id),
            self.author_headers)

    def _first_version_with_file(self):
        self._upload('blob-1')
        self._edit_paper('With a manuscript')
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        return data['version']

    def _decide_later(self, status):
        paper = db.session.query(FormResponse).get(self.paper_id)
        paper.submitted_timestamp -= timedelta(minutes=1)
        db.session.commit()
        self._decide(status, self.paper_id)

    def test_a_resubmission_with_the_old_file_is_refused(self):
        self.seed_static_data()
        version = self._first_version_with_file()
        self._decide_later('ACCEPT_W_REVISION')
        self._edit_paper('Revised title, same file')
        status, data = self._submit()
        self.assertEqual(status, 400)
        self.assertIn({'question_id': self.manuscript_id, 'error': ValidationError.NEW_FILE_REQUIRED.value},
                      data['details'])

        self._upload('blob-2')
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertEqual(data['version'], version + 1)

    def test_without_a_decision_the_old_file_may_stay(self):
        self.seed_static_data()
        version = self._first_version_with_file()
        self._edit_paper('Typo fixed, same file')
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertEqual(data['version'], version + 1)

    def test_a_repeat_click_is_not_refused(self):
        self.seed_static_data()
        self._first_version_with_file()
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertTrue(data['unchanged'])

    def test_file_ids(self):
        self.assertEqual(file_ids(json.dumps({'filename': 'a', 'rename': 'a.pdf'})), {'a'})
        self.assertEqual(file_ids(json.dumps([{'file': 'a'}, {'filename': 'b'}])), {'a', 'b'})
        self.assertEqual(file_ids('bare-id'), {'bare-id'})
        self.assertEqual(file_ids(''), set())

    def test_validation(self):
        self.assertIsNone(validate_question_settings({}))
        self.assertIsNone(validate_question_settings({'new_file_each_version': True}))
        self.assertIsNotNone(validate_question_settings({'new_file_each_version': 'yes'}))
