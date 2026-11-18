"""The decision_options form setting and changing a paper's decision."""
from app import db
from app.forms.decision_options import validate_decision_options
from app.forms.models import Form
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase
from app.outcome.models import Outcome
from app.outbox.models import OutboxMessage


class DecisionOptionsTest(PaperDecisionTestCase):

    def _set_options(self, options):
        form = db.session.query(Form).get(self.paper_form_id)
        form.settings = dict(form.settings or {}, decision_options=options)
        db.session.commit()

    def test_validation(self):
        self.assertIsNone(validate_decision_options({}))
        self.assertIsNone(validate_decision_options({'decision_options': []}))
        self.assertIsNone(validate_decision_options({'decision_options': ['ACCEPTED', 'ACCEPT_W_REVISION']}))
        self.assertIsNotNone(validate_decision_options({'decision_options': 'ACCEPTED'}))
        self.assertIsNotNone(validate_decision_options({'decision_options': ['MAYBE']}))
        self.assertIsNotNone(validate_decision_options({'decision_options': ['REVIEW']}))
        self.assertIsNotNone(validate_decision_options({'decision_options': [1]}))

    def test_form_update_rejects_unknown_decisions(self):
        self.seed_static_data()
        url = '/api/v1/forms/{}'.format(self.paper_form_id)
        status, _ = self._json('put', url, self.admin_headers, {'settings': {'decision_options': ['MAYBE']}})
        self.assertEqual(status, 400)
        status, data = self._json('put', url, self.admin_headers,
                                  {'settings': {'decision_options': ['ACCEPTED', 'REJECTED']}})
        self.assertEqual(status, 200, data)

    def test_only_offered_decisions_can_be_recorded_on_a_paper(self):
        self.seed_static_data()
        self._set_options(['ACCEPTED', 'REJECTED'])
        self.assertEqual(self._decide('WAITLIST', self.paper_id), 400)
        self.assertEqual(self._decide('ACCEPTED', self.paper_id), 201)

    def test_without_the_setting_any_decision_can_be_recorded(self):
        self.seed_static_data()
        self._set_options([])
        self.assertEqual(self._decide('WAITLIST', self.paper_id), 201)

    def test_changing_a_decision_adds_an_outcome(self):
        self.seed_static_data()
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self._decide('ACCEPTED', self.paper_id)
        outcomes = db.session.query(Outcome).order_by(Outcome.id).all()
        self.assertEqual([o.status.name for o in outcomes], ['ACCEPT_W_REVISION', 'ACCEPTED'])
        self.assertEqual([o.latest for o in outcomes], [False, True])
        self.assertEqual(self._decision(self.paper_id)[1]['status'], 'ACCEPTED')

    def test_form_create_rejects_unknown_decisions(self):
        self.seed_static_data()
        status, _ = self._json('post', '/api/v1/forms?event_id={}'.format(self.event_id), self.admin_headers,
                               {'name': {'en': 'Papers'}, 'settings': {'decision_options': ['REVIEW']}})
        self.assertEqual(status, 400)

    def test_rerecording_the_same_rejection_sends_one_email(self):
        self.seed_static_data()
        self.add_email_template('outcome-rejected', subject='rejected')
        self._decide('REJECTED', self.paper_id)
        self._decide('REJECTED', self.paper_id)
        self.assertEqual(db.session.query(OutboxMessage).filter_by(subject='rejected').count(), 1)

    def test_changing_an_acceptance_back_to_a_revision_reopens_review(self):
        self.seed_static_data()
        self._decide('ACCEPTED', self.paper_id)
        self.assertEqual(self._unallocated(), 0)
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self.assertEqual(self._unallocated(), 1)
