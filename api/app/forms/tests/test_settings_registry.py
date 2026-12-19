"""The settings registry: validation by form type, creation defaults and the
event-type presets a new form starts with."""
import json

from app import db
from app.events.models import EventType
from app.forms import notifications, settings_registry
from app.forms.models import Form
from app.utils.testing import ApiTestCase


class SettingsRegistryTest(ApiTestCase):

    def seed(self, event_type=EventType.EVENT):
        admin = self.add_user('admin@test.com', 'Admin', 'User')
        event = self.add_event(event_type=event_type, uses_new_forms=True)
        self.add_event_role('admin', admin.id, event.id)
        self.admin_id = admin.id
        self.event_id = event.id
        self.headers = self.get_auth_header_for('admin@test.com')
        self.headers['Content-Type'] = 'application/json'

    def create_form(self, form_type, settings=None):
        payload = {'event_id': self.event_id, 'form_type': form_type}
        if settings is not None:
            payload['settings'] = settings
        return self.app.post('/api/v1/forms', headers=self.headers, data=json.dumps(payload))

    def stored_settings(self, reply):
        form_id = json.loads(reply.data)['id']
        return db.session.query(Form).get(form_id).settings

    def test_journal_submission_form_starts_with_admins_notified(self):
        self.seed(EventType.JOURNAL)
        reply = self.create_form('application')
        self.assertEqual(reply.status_code, 201)
        self.assertEqual(self.stored_settings(reply)['notify_roles_on_submit'], ['admin'])

    def test_a_submission_form_starts_with_its_event_types_decisions(self):
        expected = {
            EventType.JOURNAL: ['ACCEPTED', 'ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'REJECTED'],
            EventType.CALL: ['ACCEPTED', 'REJECTED'],
            EventType.EVENT: ['REJECTED', 'WAITLIST'],
            EventType.AWARD: None,
        }
        for event_type, statuses in expected.items():
            defaults = settings_registry.creation_defaults('application', event_type)
            offered = defaults.get('decision_options')
            self.assertEqual(offered and [o['status'] for o in offered], statuses, event_type)
            self.assertIsNone(settings_registry.validate_form_settings(defaults, 'application'))

    def test_a_journal_submission_form_is_created_with_the_journal_decisions(self):
        self.seed(EventType.JOURNAL)
        reply = self.create_form('application')
        self.assertEqual(reply.status_code, 201)
        self.assertEqual(self.stored_settings(reply)['decision_options'], [
            {'status': 'ACCEPTED', 'notify': True, 'final': True, 'reopens_for_author': True},
            {'status': 'ACCEPT_W_REVISION', 'notify': True, 'final': False, 'reopens_for_author': True},
            {'status': 'REJECT_W_ENCOURAGEMENT', 'notify': True, 'final': False, 'reopens_for_author': True},
            {'status': 'REJECTED', 'notify': True, 'final': True, 'reopens_for_author': False},
        ])

    def test_other_event_types_start_with_nobody_notified(self):
        self.seed(EventType.EVENT)
        reply = self.create_form('application')
        self.assertEqual(reply.status_code, 201)
        self.assertNotIn('notify_roles_on_submit', self.stored_settings(reply))

    def test_a_setting_given_at_creation_wins_over_the_preset(self):
        self.seed(EventType.JOURNAL)
        reply = self.create_form('application', {'notify_roles_on_submit': []})
        self.assertEqual(reply.status_code, 201)
        settings = self.stored_settings(reply)
        self.assertEqual(settings['notify_roles_on_submit'], [])
        self.assertTrue(settings['page_per_section'])

    def test_preset_is_not_shared_between_forms(self):
        first = settings_registry.creation_defaults('application', EventType.JOURNAL)
        first['notify_roles_on_submit'].append('reviewer')
        second = settings_registry.creation_defaults('application', EventType.JOURNAL)
        self.assertEqual(second['notify_roles_on_submit'], ['admin'])

    def test_a_setting_of_another_form_type_is_refused_at_creation(self):
        self.seed()
        reply = self.create_form('application', {'review_each_version': True})
        self.assertEqual(reply.status_code, 400)
        self.assertIn('review_each_version', json.loads(reply.data)['message'])

    def test_a_setting_of_another_form_type_is_refused_on_update(self):
        self.seed()
        form_id = json.loads(self.create_form('application').data)['id']
        reply = self.app.put('/api/v1/forms/{}'.format(form_id), headers=self.headers,
                             data=json.dumps({'settings': {'num_reviews_required': 2}}))
        self.assertEqual(reply.status_code, 400)

    def test_validation_by_form_type(self):
        validate = settings_registry.validate_form_settings
        self.assertIsNone(validate({'decision_options': [{'status': 'ACCEPTED'}]}, 'application'))
        self.assertIsNotNone(validate({'decision_options': [{'status': 'ACCEPTED'}]}, 'review'))
        self.assertIsNotNone(validate({'num_reviews_required': 0}, 'review'))
        self.assertIsNone(validate({'notify_roles_on_submit': ['admin']}, 'review'))
        self.assertIsNone(validate({'notify_roles_on_submit': ['admin']}, None))
        self.assertIsNotNone(validate({'notify_roles_on_submit': ['nobody']}, 'registration'))

    def test_unregistered_keys_are_left_alone(self):
        self.assertIsNone(settings_registry.validate_form_settings({'something_else': 1}, 'application'))

    def test_review_defaults(self):
        defaults = settings_registry.creation_defaults('review')
        self.assertEqual(defaults['num_reviews_required'], 3)
        self.assertFalse(defaults['page_per_section'])
        self.assertFalse(defaults['review_each_version'])

    def test_a_form_that_never_stored_a_setting_behaves_as_its_default(self):
        self.seed()
        form = Form(event_id=self.event_id, created_by_user_id=self.admin_id, form_type='review')
        form.settings = {}
        self.assertEqual(settings_registry.form_setting(form, 'num_reviews_required'), 3)
        form.settings = {'num_reviews_required': 1}
        self.assertEqual(settings_registry.form_setting(form, 'num_reviews_required'), 1)

    def test_question_settings_are_validated(self):
        validate = settings_registry.validate_question_settings
        self.assertIsNone(validate('long-text', {'visible_to_applicant': True}))
        self.assertIsNotNone(validate('numeric', {'visible_to_applicant': True}))
        self.assertIsNotNone(validate('file', {'new_file_each_version': 'yes'}))
        self.assertIsNone(validate('file', None))


class SettingsRegistryEndpointTest(ApiTestCase):

    def test_editor_reads_the_decisions_roles_and_setting_scopes(self):
        self.add_user('someone@example.com', 'Some', 'One')
        response = self.app.get('/api/v1/form-settings',
                                headers=self.get_auth_header_for('someone@example.com'))
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['decisions'],
                         ['ACCEPTED', 'ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'REJECTED', 'WAITLIST'])
        self.assertEqual(data['event_roles'], list(notifications.EVENT_ROLES))
        self.assertEqual(data['form_settings']['decision_options'], ['application'])
        self.assertEqual(data['form_settings']['review_each_version'], ['review'])
        self.assertIsNone(data['form_settings']['notify_roles_on_submit'])

    def test_it_needs_a_login(self):
        self.assertEqual(self.app.get('/api/v1/form-settings').status_code, 401)
