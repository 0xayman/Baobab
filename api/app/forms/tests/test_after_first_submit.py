"""Questions marked after_first_submit: hidden, and not required, until the
response has been submitted once."""
from app import db
from app.forms.after_first_submit import validate_question_settings
from app.forms.models import FormQuestion, FormQuestionTranslation, FormResponse
from app.forms.tests.test_review_rounds import ReviewRoundsTestCase


class AfterFirstSubmitTest(ReviewRoundsTestCase):

    def seed_static_data(self):
        super().seed_static_data()
        title = db.session.query(FormQuestion).get(self.title_id)
        letter = FormQuestion(form_id=self.paper_form_id, section_id=title.section_id, order=2,
                              question_type='long-text', is_required=True,
                              settings={'after_first_submit': True})
        db.session.add(letter)
        db.session.flush()
        db.session.add(FormQuestionTranslation(letter.id, 'en', 'Letter to reviewers'))
        db.session.commit()
        self.letter_id = letter.id

    def _submit(self):
        return self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.paper_form_id, self.paper_id),
            self.author_headers)

    def test_the_first_submission_does_not_need_it(self):
        self.seed_static_data()
        # _submit_paper creates a new paper and submits it once, without the letter.
        another = self._submit_paper('Another paper')
        self.assertEqual(db.session.query(FormResponse).get(another).version, 1)

    def test_resubmitting_after_a_withdrawal_needs_it(self):
        self.seed_static_data()
        status, data = self._json(
            'post', '/api/v1/forms/{}/responses/{}/withdraw'.format(self.paper_form_id, self.paper_id),
            self.author_headers)
        self.assertEqual(status, 200, data)
        status, data = self._submit()
        self.assertEqual(status, 400)
        self.assertIn(self.letter_id, [d['question_id'] for d in data['details']])

    def test_a_resubmission_needs_it(self):
        self.seed_static_data()
        self._edit_paper('Second title')
        status, data = self._submit()
        self.assertEqual(status, 400)
        self.assertIn(self.letter_id, [d['question_id'] for d in data['details']])

        status, data = self._json(
            'put', '/api/v1/forms/{}/responses'.format(self.paper_form_id), self.author_headers,
            {'response_id': self.paper_id, 'answers': [{'question_id': self.letter_id, 'value': 'Dear reviewers'}]})
        self.assertEqual(status, 200, data)
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertEqual(data['version'], 2)

    def test_saving_an_edit_does_not_need_it_yet(self):
        self.seed_static_data()
        url = '/api/v1/forms/{}/responses'.format(self.paper_form_id)
        status, data = self._json('put', url, self.author_headers, {
            'response_id': self.paper_id, 'answers': [{'question_id': self.title_id, 'value': ''}]})
        self.assertEqual(status, 400)
        # The edit is refused for the title it blanks, not for the letter.
        self.assertEqual({d['question_id'] for d in data['details']}, {self.title_id})

        status, data = self._json('put', url, self.author_headers, {
            'response_id': self.paper_id, 'answers': [{'question_id': self.title_id, 'value': 'Second title'}]})
        self.assertEqual(status, 200, data)

    def test_submitting_again_unchanged_does_not_ask_for_it(self):
        self.seed_static_data()
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertTrue(data['unchanged'])
        self.assertEqual(data['version'], 1)

    def test_validation(self):
        self.assertIsNone(validate_question_settings({}))
        self.assertIsNone(validate_question_settings({'after_first_submit': True}))
        self.assertIsNotNone(validate_question_settings({'after_first_submit': 'yes'}))

    def test_structure_update_rejects_a_malformed_setting(self):
        self.seed_static_data()
        status, data = self._json('get', '/api/v1/forms/{}/structure?include_inactive=true'.format(self.paper_form_id),
                                  self.admin_headers)
        self.assertEqual(status, 200, data)
        data['sections'][0]['questions'][0]['settings'] = {'after_first_submit': 'yes'}
        status, result = self._json('put', '/api/v1/forms/{}/structure'.format(self.paper_form_id),
                                    self.admin_headers, data)
        self.assertEqual(status, 400, result)
