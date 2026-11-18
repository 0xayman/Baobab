from app import app, db
from app.events.models import Event, EventRole, EventType
from app.forms.models import Form, FormResponse, FormResponseVersion
from app.outcome.models import Outcome
from app.users.models import AppUser
from app.utils.seed_jaisd_demo import ACCOUNTS, EVENT_KEY
from app.utils.testing import ApiTestCase


SEEDED_STATE = {
    # Three submitted papers with 2, 1 and 3 versions, one with 1, and a draft.
    'paper_versions': [0, 1, 1, 2, 3],
    'stored_versions': 7,
    'decisions': ['ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'REVIEW'],
    'review_assignments': 4,
}


class SeedJaisdDemoCommandTest(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.org_id = self.add_organisation(domain='localhost').id
        self.runner = app.test_cli_runner()

    def seed(self, *args):
        return self.runner.invoke(args=['seed-jaisd-demo', *args],
                                  env={'BAOBAB_TEST_PASSWORD': 'seed-pw'})

    def state(self):
        db.session.expire_all()
        event = Event.query.filter_by(key=EVENT_KEY).one()
        paper_form = Form.query.filter_by(event_id=event.id, form_type='application').one()
        review_form = Form.query.filter_by(event_id=event.id, form_type='review').one()
        papers = FormResponse.query.filter_by(form_id=paper_form.id).all()
        return {
            'paper_versions': sorted(p.version for p in papers),
            'stored_versions': FormResponseVersion.query.count(),
            'decisions': sorted(o.status.name for o in Outcome.query.filter_by(event_id=event.id)),
            'review_assignments': FormResponse.query.filter_by(form_id=review_form.id).count(),
        }

    def test_seeds_a_journal_with_versions_and_decisions(self):
        result = self.seed()
        self.assertEqual(result.exit_code, 0, result.output)

        event = Event.query.filter_by(key=EVENT_KEY).one()
        self.assertEqual(event.event_type, EventType.JOURNAL)
        self.assertEqual(event.organisation_id, self.org_id)
        self.assertTrue(event.uses_new_forms)
        self.assertTrue(event.is_application_open)

        users = {role: AppUser.query.filter_by(email=email).one()
                 for role, (email, _, _) in ACCOUNTS.items()}
        roles = {(r.user_id, r.role) for r in EventRole.query.filter_by(event_id=event.id)}
        self.assertEqual(roles, {(users['editor'].id, 'admin'), (users['reviewer'].id, 'reviewer')})

        paper_form = Form.query.filter_by(event_id=event.id, form_type='application').one()
        self.assertTrue(paper_form.multiple_responses)
        self.assertEqual(self.state(), SEEDED_STATE)
        self.assertIn('v3', result.output)

    def test_running_again_changes_nothing(self):
        self.seed()

        result = self.seed()

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.state(), SEEDED_STATE)

    def test_reset_restores_the_seeded_state(self):
        self.seed()
        event_id = Event.query.filter_by(key=EVENT_KEY).one().id
        Outcome.query.filter_by(event_id=event_id).delete()
        db.session.commit()
        self.assertEqual(self.state()['decisions'], [])

        result = self.seed('--reset')

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.state(), SEEDED_STATE)

    def test_requires_a_password(self):
        result = self.runner.invoke(args=['seed-jaisd-demo'], env={'BAOBAB_TEST_PASSWORD': ''})

        self.assertNotEqual(result.exit_code, 0)
        self.assertIn('BAOBAB_TEST_PASSWORD', result.output)
