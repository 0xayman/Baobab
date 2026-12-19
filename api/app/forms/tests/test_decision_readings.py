"""Which decision each screen shows (app/outcome/decisions.py)."""
from app import db
from app.forms.models import Form, FormResponse
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase


class DecisionReadingsTest(PaperDecisionTestCase):

    def _card(self):
        status, data = self._json('get', '/api/v1/event-by-key?event_key=ROUNDS2026&language=en',
                                  self.author_headers)
        self.assertEqual(status, 200, data)
        return data['status']

    def _listed(self):
        status, data = self._json(
            'get', '/api/v1/forms/{}/responses/admin?event_id={}'.format(self.paper_form_id, self.event_id),
            self.admin_headers)
        self.assertEqual(status, 200, data)
        return {r['id']: r for r in data['responses']}

    def test_the_card_shows_the_decision_on_an_only_paper(self):
        self.seed_static_data()
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self.assertEqual(self._card()['outcome_status'], 'ACCEPT_W_REVISION')

    def test_the_card_names_the_paper_for_several_papers(self):
        self.seed_static_data()
        self._decide('REJECTED', self.paper_id)
        self._submit_paper('Another paper')
        card = self._card()
        self.assertEqual(card['outcome_status'], 'REJECTED')
        self.assertEqual(card['outcome_paper_title'], 'First title')

    def test_the_card_says_whether_the_form_takes_several_submissions(self):
        self.seed_static_data()
        self.assertTrue(self._card()['several_submissions'])
        form = db.session.query(Form).get(self.paper_form_id)
        form.multiple_responses = False
        db.session.commit()
        self.assertFalse(self._card()['several_submissions'])

    def test_the_card_does_not_name_an_only_paper(self):
        self.seed_static_data()
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self.assertIsNone(self._card()['outcome_paper_title'])

    def test_the_card_shows_an_unlinked_decision_for_several_papers(self):
        # An award or call taking several nominations: the decision is about
        # the person, and no paper has one of its own.
        self.seed_static_data()
        self._submit_paper('Another paper')
        self.assertEqual(self._decide('REJECTED'), 201)
        card = self._card()
        self.assertEqual(card['outcome_status'], 'REJECTED')
        self.assertIsNone(card['outcome_paper_title'])

    def test_the_card_hides_an_unlinked_decision_a_paper_contradicts(self):
        self.seed_static_data()
        self._submit_paper('Another paper')
        self.assertEqual(self._decide('ACCEPTED', self.paper_id), 201)
        self.assertEqual(self._decide('REJECTED'), 201)
        card = self._card()
        self.assertIsNone(card['outcome_status'])
        self.assertIsNone(card['outcome_paper_title'])
        self.assertEqual(card['application_status'], 'Submitted')

    def test_the_card_names_a_withdrawn_papers_decision_beside_another_paper(self):
        self.seed_static_data()
        self.assertEqual(self._decide('REJECTED', self.paper_id), 201)
        self._submit_paper('Another paper')
        paper = db.session.query(FormResponse).get(self.paper_id)
        paper.is_withdrawn = True
        db.session.commit()
        card = self._card()
        self.assertEqual(card['outcome_status'], 'REJECTED')
        self.assertEqual(card['outcome_paper_title'], 'First title')

    def test_the_response_list_shows_each_papers_decision(self):
        self.seed_static_data()
        second_paper = self._submit_paper('Another paper')
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self._decide('ACCEPTED', self.paper_id)

        listed = self._listed()
        self.assertEqual(listed[self.paper_id]['decision']['status'], 'ACCEPTED')
        self.assertIsNone(listed[second_paper]['decision'])

    def test_a_status_this_code_does_not_know_does_not_break_the_screens(self):
        # For example one recorded by newer code before a rollback.
        self.seed_static_data()
        self.assertEqual(self._decide('ACCEPTED', self.paper_id), 201)
        db.session.execute(db.text("UPDATE outcome SET status = 'MADE_UP'"))
        db.session.commit()
        db.session.expire_all()

        self.assertEqual(self._card()['outcome_status'], 'MADE_UP')
        self.assertEqual(self._listed()[self.paper_id]['decision']['status'], 'MADE_UP')
        status, data = self._json(
            'get', '/api/v1/forms/{}/responses?event_id={}'.format(self.paper_form_id, self.event_id),
            self.author_headers)
        self.assertEqual(status, 200, data)
        status, _ = self._json('get', '/api/v1/events?language=en', self.author_headers)
        self.assertEqual(status, 200)
