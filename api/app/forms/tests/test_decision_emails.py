"""Decision emails to the author, and the notify flag on /api/v1/outcome."""
from app import db
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase
from app.outbox.models import OutboxMessage


class DecisionEmailTest(PaperDecisionTestCase):

    def _decide_with(self, status, notify=None, response_id='paper'):
        params = 'event_id={}&user_id={}&outcome={}'.format(self.event_id, self.author_id, status)
        if response_id is not None:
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

    def test_each_new_decision_has_its_email(self):
        self.seed_static_data()
        self._decide_with('ACCEPTED', notify=True)
        self._decide_with('REJECT_W_ENCOURAGEMENT', notify=True)
        subjects = [m.subject for m in self._author_emails()]
        self.assertEqual(len(subjects), 2)
        self.assertIn('has been accepted', subjects[0])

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
        self._decide_with('ACCEPT_W_REVISION', notify=True, response_id=None)
        emails = self._author_emails()
        self.assertEqual(len(emails), 1)
        self.assertNotIn('First title', emails[0].body_text)
