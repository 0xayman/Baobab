"""notify_roles_on_submit: emailing chosen event roles when a response is submitted."""
from app import db
from datetime import timedelta

from app.forms.models import Form, FormAnswer, FormResponse
from app.outcome.models import Outcome, Status
from app.forms.notifications import validate_notify_roles
from app.forms.tests.test_new_form_system import NewFormSystemTestCase
from app.outbox.models import OutboxMessage
from app.users.models import AppUser


class NotifyRolesOnSubmitTest(NewFormSystemTestCase):

    def setUp(self):
        super().setUp()
        self.editor = self.add_user('editor@test.com', 'Sub', 'Editor')
        self.add_event_role('submissions-editor', self.editor.id, self.event_id)
        # An editor who is also an admin is emailed once.
        self.add_event_role('submissions-editor', self.admin_id, self.event_id)
        db.session.commit()

    def _set_roles(self, form_id, roles):
        form = db.session.query(Form).get(form_id)
        form.settings = dict(form.settings or {}, notify_roles_on_submit=roles)
        db.session.commit()

    def _submit(self, form_id, response_id, email):
        return self._json('post', '/api/v1/forms/{}/responses/{}/submit'.format(form_id, response_id), email)

    def _staff_emails(self):
        return (db.session.query(OutboxMessage)
                .filter(OutboxMessage.channel == 'email',
                        db.or_(OutboxMessage.subject.like('New submission:%'),
                               OutboxMessage.subject.like('Version % submitted:%')))
                .order_by(OutboxMessage.id).all())

    def test_nobody_is_emailed_without_the_setting(self):
        response_id = self._application(self.applicant_id, submitted=False)
        response, _ = self._submit(self.app_form_id, response_id, 'applicant@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._staff_emails(), [])
        # The author's own confirmation is unchanged, and goes to them alone.
        confirmations = self._emails('application-submitted')
        self.assertEqual([m.recipient for m in confirmations], ['applicant@test.com'])

    def test_chosen_roles_are_emailed_once_each(self):
        self._set_roles(self.app_form_id, ['admin', 'submissions-editor'])
        response_id = self._application(self.applicant_id, title='Flood maps', submitted=False)
        self._submit(self.app_form_id, response_id, 'applicant@test.com')

        emails = self._staff_emails()
        self.assertEqual(sorted(m.recipient for m in emails), ['admin@test.com', 'editor@test.com'])
        self.assertTrue(emails[0].subject.startswith('New submission: Application'))
        self.assertIn('Flood maps', emails[0].body_text)
        self.assertIn('form-responses/{}/{}'.format(self.app_form_id, response_id), emails[0].body_text)

    def test_resubmission_names_the_version(self):
        self._set_roles(self.app_form_id, ['submissions-editor'])
        response_id = self._application(self.applicant_id, submitted=False)
        self._submit(self.app_form_id, response_id, 'applicant@test.com')
        answer = db.session.query(FormAnswer).filter_by(
            response_id=response_id, question_id=self.identifier_q_id).first()
        answer.value = 'A better title'
        db.session.commit()
        self._submit(self.app_form_id, response_id, 'applicant@test.com')

        subjects = [m.subject for m in self._staff_emails() if m.recipient == 'editor@test.com']
        self.assertEqual(len(subjects), 2)
        self.assertTrue(subjects[1].startswith('Version 2 submitted: Application'))

    def _editor_emails(self):
        return [m for m in self._staff_emails() if m.recipient == 'editor@test.com']

    def _confirmations(self):
        return (db.session.query(OutboxMessage)
                .filter_by(channel='email', template_key='application-submitted').all())

    def test_submitting_twice_without_changes_emails_once(self):
        self._set_roles(self.app_form_id, ['submissions-editor'])
        response_id = self._application(self.applicant_id, submitted=False)
        first, _ = self._submit(self.app_form_id, response_id, 'applicant@test.com')
        submitted_at = db.session.query(FormResponse).get(response_id).submitted_timestamp
        second, data = self._submit(self.app_form_id, response_id, 'applicant@test.com')

        self.assertEqual((first.status_code, second.status_code), (200, 200))
        self.assertEqual(data['version'], 1)
        self.assertTrue(data['unchanged'])
        self.assertEqual(len(self._editor_emails()), 1)
        self.assertEqual(len(self._confirmations()), 1)
        # Nothing about the submission changed, its time included.
        self.assertEqual(db.session.query(FormResponse).get(response_id).submitted_timestamp, submitted_at)

    def test_an_unchanged_resubmit_after_a_decision_is_announced(self):
        self._set_roles(self.app_form_id, ['submissions-editor'])
        response_id = self._application(self.applicant_id, submitted=False)
        self._submit(self.app_form_id, response_id, 'applicant@test.com')
        paper = db.session.query(FormResponse).get(response_id)
        paper.submitted_timestamp -= timedelta(minutes=1)
        outcome = Outcome(self.event_id, self.applicant_id, Status.ACCEPT_W_REVISION, self.admin_id)
        db.session.add(outcome)
        db.session.flush()
        outcome.link_response(paper)
        db.session.commit()

        self._submit(self.app_form_id, response_id, 'applicant@test.com')

        self.assertEqual(len(self._editor_emails()), 2)
        self.assertEqual(len(self._confirmations()), 2)

    def test_resubmitting_after_a_withdrawal_is_announced(self):
        self._set_roles(self.app_form_id, ['submissions-editor'])
        response_id = self._application(self.applicant_id, submitted=False)
        self._submit(self.app_form_id, response_id, 'applicant@test.com')
        withdrawn, _ = self._json('post', '/api/v1/forms/{}/responses/{}/withdraw'.format(
            self.app_form_id, response_id), 'applicant@test.com')
        self.assertEqual(withdrawn.status_code, 200)

        self._submit(self.app_form_id, response_id, 'applicant@test.com')

        self.assertEqual(len(self._editor_emails()), 2)

    def test_a_review_submitted_twice_emails_once(self):
        self._set_roles(self.review_form_id, ['submissions-editor'])
        application_id = self._application(self.applicant_id, title='Flood maps')
        review_id = self._response(self.review_form_id, self.reviewer_id,
                                   {self.score_q_id: '4'}, linked_response_id=application_id)
        self._submit(self.review_form_id, review_id, 'reviewer@test.com')
        self._submit(self.review_form_id, review_id, 'reviewer@test.com')

        self.assertEqual(len(self._editor_emails()), 1)
    def test_the_authors_confirmation_names_a_resubmitted_version(self):
        # Test events override this email with placeholder text; use the default.
        from app.email_template.models import EmailTemplate
        db.session.query(EmailTemplate).filter_by(key='application-submitted').delete()
        db.session.commit()
        response_id = self._application(self.applicant_id, title='Flood maps', submitted=False)
        self._submit(self.app_form_id, response_id, 'applicant@test.com')
        answer = db.session.query(FormAnswer).filter_by(
            response_id=response_id, question_id=self.identifier_q_id).first()
        answer.value = 'Flood maps from radar'
        db.session.commit()
        self._submit(self.app_form_id, response_id, 'applicant@test.com')

        confirmations = (db.session.query(OutboxMessage)
                         .filter_by(channel='email', template_key='application-submitted').all())
        first, second = sorted(confirmations, key=lambda m: m.id)
        # A first submission keeps the wording it always had.
        self.assertIn('Thank you for applying to', first.body_text)
        self.assertNotIn('version', first.subject.lower())
        self.assertIn('Version 2 of your submission', second.subject)
        self.assertIn('Thank you for submitting version 2 of "Flood maps from radar"', second.body_text)
        self.assertNotIn('Thank you for applying', second.body_text)

    def test_a_submitted_review_emails_the_review_forms_roles(self):
        self._set_roles(self.review_form_id, ['submissions-editor'])
        application_id = self._application(self.applicant_id, title='Flood maps')
        review_id = self._response(self.review_form_id, self.reviewer_id,
                                   {self.score_q_id: '4'}, linked_response_id=application_id)
        response, data = self._submit(self.review_form_id, review_id, 'reviewer@test.com')
        self.assertEqual(response.status_code, 200, data)

        emails = self._staff_emails()
        self.assertEqual(sorted(m.recipient for m in emails), ['admin@test.com', 'editor@test.com'])
        self.assertTrue(emails[0].subject.startswith('New submission: Review'))
        self.assertIn('Flood maps', emails[0].body_text)

    def test_inactive_and_deleted_users_are_not_emailed(self):
        self._set_roles(self.app_form_id, ['submissions-editor'])
        editor = db.session.query(AppUser).filter_by(email='editor@test.com').first()
        editor.active = False
        admin = db.session.query(AppUser).get(self.admin_id)
        admin.is_deleted = True
        db.session.commit()
        response_id = self._application(self.applicant_id, submitted=False)
        self._submit(self.app_form_id, response_id, 'applicant@test.com')
        self.assertEqual(self._staff_emails(), [])

    def test_the_submitter_is_not_emailed_about_their_own_submission(self):
        self._set_roles(self.app_form_id, ['admin'])
        response_id = self._response(self.app_form_id, self.admin_id, {self.identifier_q_id: 'Mine'})
        self._submit(self.app_form_id, response_id, 'admin@test.com')
        self.assertEqual(self._staff_emails(), [])


class NotifyRolesValidationTest(NewFormSystemTestCase):

    def test_validation(self):
        self.assertIsNone(validate_notify_roles({}))
        self.assertIsNone(validate_notify_roles({'notify_roles_on_submit': []}))
        self.assertIsNone(validate_notify_roles({'notify_roles_on_submit': ['admin', 'submissions-editor']}))
        self.assertIsNotNone(validate_notify_roles({'notify_roles_on_submit': 'admin'}))
        self.assertIsNotNone(validate_notify_roles({'notify_roles_on_submit': ['admin', 'editor']}))
        self.assertIsNotNone(validate_notify_roles({'notify_roles_on_submit': [1]}))

    def test_form_create_rejects_unknown_roles(self):
        response, _ = self._json('post', '/api/v1/forms?event_id={}'.format(self.event_id), 'admin@test.com',
                                 {'name': {'en': 'Survey'}, 'settings': {'notify_roles_on_submit': ['boss']}})
        self.assertEqual(response.status_code, 400)
        self.assertIn('notify_roles_on_submit', response.data.decode())

    def test_form_update_rejects_unknown_roles(self):
        url = '/api/v1/forms/{}'.format(self.app_form_id)
        response, _ = self._json('put', url, 'admin@test.com',
                                 {'settings': {'notify_roles_on_submit': ['editor']}})
        self.assertEqual(response.status_code, 400)
        response, data = self._json('put', url, 'admin@test.com',
                                    {'settings': {'notify_roles_on_submit': ['submissions-editor']}})
        self.assertEqual(response.status_code, 200, data)
        self.assertEqual(db.session.query(Form).get(self.app_form_id).settings['notify_roles_on_submit'],
                         ['submissions-editor'])
