"""Questions marked after_decision: hidden, and not required, until the
response's latest decision is one of the listed ones."""
from datetime import timedelta

from app import db
from app.forms.after_decision import validate_question_settings
from app.forms.models import FormQuestion, FormQuestionTranslation, FormResponse
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase


class AfterDecisionTest(PaperDecisionTestCase):

    def seed_static_data(self):
        super().seed_static_data()
        title = db.session.query(FormQuestion).get(self.title_id)
        sources = FormQuestion(form_id=self.paper_form_id, section_id=title.section_id, order=2,
                               question_type='long-text', is_required=True,
                               settings={'after_decision': ['ACCEPTED']})
        db.session.add(sources)
        db.session.flush()
        db.session.add(FormQuestionTranslation(sources.id, 'en', 'Final source files'))
        db.session.commit()
        self.sources_id = sources.id

    def _submit(self):
        return self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.paper_form_id, self.paper_id),
            self.author_headers)

    def _decide_later(self, status):
        paper = db.session.query(FormResponse).get(self.paper_id)
        paper.submitted_timestamp -= timedelta(minutes=1)
        db.session.commit()
        self._decide(status, self.paper_id)

    def _answer_sources(self):
        status, data = self._json(
            'put', '/api/v1/forms/{}/responses'.format(self.paper_form_id), self.author_headers,
            {'response_id': self.paper_id, 'answers': [{'question_id': self.sources_id, 'value': 'sources.zip'}]})
        self.assertEqual(status, 200, data)

    def test_not_needed_before_the_decision(self):
        self.seed_static_data()
        self._edit_paper('Second title')
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertIsNone(data['decision_status'])

    def test_not_needed_after_another_decision(self):
        self.seed_static_data()
        self._decide_later('ACCEPT_W_REVISION')
        self._edit_paper('Revised title')
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertEqual(data['decision_status'], 'ACCEPT_W_REVISION')

    def test_needed_once_the_decision_is_listed(self):
        self.seed_static_data()
        self._decide_later('ACCEPTED')
        self._edit_paper('Final title')
        status, data = self._submit()
        self.assertEqual(status, 400)
        self.assertIn(self.sources_id, [d['question_id'] for d in data['details']])

        self._answer_sources()
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertEqual(data['decision_status'], 'ACCEPTED')

    def test_validation(self):
        self.assertIsNone(validate_question_settings({}))
        self.assertIsNone(validate_question_settings({'after_decision': []}))
        self.assertIsNone(validate_question_settings({'after_decision': ['ACCEPTED', 'ACCEPT_W_REVISION']}))
        self.assertIsNotNone(validate_question_settings({'after_decision': ['REVIEW']}))
        self.assertIsNotNone(validate_question_settings({'after_decision': 'ACCEPTED'}))

    def test_structure_update_rejects_a_malformed_setting(self):
        self.seed_static_data()
        status, data = self._json('get', '/api/v1/forms/{}/structure?include_inactive=true'.format(self.paper_form_id),
                                  self.admin_headers)
        self.assertEqual(status, 200, data)
        data['sections'][0]['questions'][0]['settings'] = {'after_decision': ['NOT_A_DECISION']}
        status, result = self._json('put', '/api/v1/forms/{}/structure'.format(self.paper_form_id),
                                    self.admin_headers, data)
        self.assertEqual(status, 400, result)
