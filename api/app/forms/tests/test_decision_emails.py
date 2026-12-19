"""Decision emails to the author, and the notify flag on /api/v1/outcome."""
from app import db
from app.forms.decision_options import option
from app.forms.models import Form
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase
from app.outbox.models import OutboxMessage


class DecisionEmailTest(PaperDecisionTestCase):

    def _decide_with(self, status, notify=None, with_paper=True):
        params = 'event_id={}&user_id={}&outcome={}'.format(self.event_id, self.author_id, status)
        if with_paper:
            params += '&response_id={}'.format(self.paper_id)
        if notify is not None:
            params += '&notify={}'.format('true' if notify else 'false')
        response = self.app.post('/api/v1/outcome?' + params, headers=self.admin_headers)
        self.assertEqual(response.status_code, 201)

    def _author_emails(self):
        return (db.session.query(OutboxMessage)
                .filter(OutboxMessage.recipient == 'author@example.com',
                        OutboxMessage.subject.like('Your submission%'))
                .all())

    def test_revision_decisions_send_nothing_unless_asked(self):
        self.seed_static_data()
        self._decide_with('ACCEPT_W_REVISION')
        self.assertEqual(self._author_emails(), [])

    def test_notify_sends_the_decision_email_naming_the_paper(self):
        self.seed_static_data()
        self._decide_with('ACCEPT_W_REVISION', notify=True)
        emails = self._author_emails()
        self.assertEqual(len(emails), 1)
        self.assertIn('accepted with minor revision', emails[0].subject)
        self.assertIn('First title', emails[0].body_text)

    def test_the_email_gives_the_forms_name_for_the_decision(self):
        self.seed_static_data()
        self._paper_form_options(option('ACCEPT_W_REVISION', label={'en': 'Minor revision'}))
        self._decide_with('ACCEPT_W_REVISION', notify=True)
        self.assertIn('Decision: Minor revision', self._author_emails()[0].body_text)

    def test_the_email_has_no_decision_line_without_a_name(self):
        self.seed_static_data()
        self._decide_with('ACCEPT_W_REVISION', notify=True)
        self.assertNotIn('Decision:', self._author_emails()[0].body_text)

    def test_each_new_decision_has_its_email(self):
        self.seed_static_data()
        self._decide_with('ACCEPTED', notify=True)
        self._decide_with('REJECT_W_ENCOURAGEMENT', notify=True)
        subjects = sorted(m.subject for m in self._author_emails())
        self.assertEqual(len(subjects), 2)
        # One acceptance, and one rejection with encouragement (which has the
        # plain "Your submission to <journal>" subject).
        self.assertEqual(sum(s.endswith('has been accepted') for s in subjects), 1)

    def test_notify_false_holds_back_a_rejection(self):
        self.seed_static_data()
        self.add_email_template('outcome-rejected', subject='rejected')
        self._decide_with('REJECTED', notify=False)
        self.assertEqual(db.session.query(OutboxMessage).filter_by(subject='rejected').count(), 0)

    def test_rejections_are_still_emailed_by_default(self):
        self.seed_static_data()
        self.add_email_template('outcome-rejected', subject='rejected')
        self._decide_with('REJECTED')
        self.assertEqual(db.session.query(OutboxMessage).filter_by(subject='rejected').count(), 1)

    def test_a_decision_on_the_person_can_be_emailed_without_a_paper(self):
        self.seed_static_data()
        self._decide_with('ACCEPT_W_REVISION', notify=True, with_paper=False)
        emails = self._author_emails()
        self.assertEqual(len(emails), 1)
        self.assertNotIn('First title', emails[0].body_text)

    def _paper_form_options(self, *options):
        form = db.session.query(Form).get(self.paper_form_id)
        form.settings = dict(form.settings, decision_options=list(options))
        db.session.commit()

    def test_a_decision_on_the_person_follows_the_form_option(self):
        self.seed_static_data()
        self.add_email_template('outcome-rejected', subject='rejected')
        self._paper_form_options(option('ACCEPT_W_REVISION', notify=True), option('REJECTED'))

        self._decide_with('ACCEPT_W_REVISION', with_paper=False)
        self.assertEqual(len(self._author_emails()), 1)
        self._decide_with('REJECTED', with_paper=False)
        self.assertEqual(db.session.query(OutboxMessage).filter_by(subject='rejected').count(), 0)

    def test_a_decision_on_the_person_the_form_does_not_offer_is_not_emailed_by_default(self):
        self.seed_static_data()
        self.add_email_template('outcome-waitlist', subject='waitlisted')
        self._paper_form_options(option('ACCEPTED'))
        self._decide_with('WAITLIST', with_paper=False)
        self.assertEqual(db.session.query(OutboxMessage).filter_by(subject='waitlisted').count(), 0)
        self._decide_with('WAITLIST', notify=True, with_paper=False)
        self.assertEqual(db.session.query(OutboxMessage).filter_by(subject='waitlisted').count(), 1)

    def test_acceptance_sends_nothing_unless_asked(self):
        self.seed_static_data()
        self._decide_with('ACCEPTED')
        self.assertEqual(self._author_emails(), [])

    def test_the_same_decision_twice_is_emailed_once(self):
        self.seed_static_data()
        self._decide_with('ACCEPT_W_REVISION', notify=True)
        self._decide_with('ACCEPT_W_REVISION', notify=True)
        self.assertEqual(len(self._author_emails()), 1)

    def test_an_invalid_notify_is_refused(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/outcome?event_id={}&user_id={}&outcome=ACCEPTED&notify=maybe'.format(
            self.event_id, self.author_id), headers=self.admin_headers)
        self.assertEqual(response.status_code, 400)
