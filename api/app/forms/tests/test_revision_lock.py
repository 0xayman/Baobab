"""reopens_for_author: a submitted paper is locked until a decision that
reopens it is made on its current version."""
from datetime import timedelta

from app import db
from app.forms.models import Form, FormResponse
from app.forms.decision_options import option, validate_decision_options
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase


class RevisionLockTest(PaperDecisionTestCase):

    def _lock(self, decisions=('ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'ACCEPTED')):
        """Offer the four journal decisions, `decisions` reopening the paper."""
        form = db.session.query(Form).get(self.paper_form_id)
        form.settings = dict(form.settings or {}, decision_options=[
            option(status, reopens_for_author=status in decisions)
            for status in ('ACCEPTED', 'ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'REJECTED')])
        db.session.commit()

    def _decide_later(self, status):
        """Record a decision some time after the paper's latest submission, as
        happens in practice; a decision within the same millisecond would
        depend on the clock never stepping back."""
        paper = db.session.query(FormResponse).get(self.paper_id)
        paper.submitted_timestamp -= timedelta(minutes=1)
        db.session.commit()
        self._decide(status, self.paper_id)

    def _edit(self, title):
        status, _ = self._json(
            'put', '/api/v1/forms/{}/responses'.format(self.paper_form_id), self.author_headers,
            {'response_id': self.paper_id, 'answers': [{'question_id': self.title_id, 'value': title}]})
        return status

    def _resubmit(self):
        status, _ = self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.paper_form_id, self.paper_id),
            self.author_headers)
        return status

    def test_without_the_setting_nothing_is_locked(self):
        self.seed_static_data()
        self.assertEqual(self._edit('Changed'), 200)
        self.assertEqual(self._resubmit(), 200)

    def test_a_submitted_paper_is_locked_until_a_revision_decision(self):
        self.seed_static_data()
        self._lock()
        self.assertEqual(self._edit('Changed'), 403)
        self.assertEqual(self._resubmit(), 403)

        self._decide_later('ACCEPT_W_REVISION')
        self.assertEqual(self._edit('Revised'), 200)
        self.assertEqual(self._resubmit(), 200)
        # The new version locks again until its own decision.
        self.assertEqual(self._edit('Again'), 403)

    def test_a_decision_not_listed_keeps_it_locked(self):
        self.seed_static_data()
        self._lock()
        self._decide('REJECTED', self.paper_id)
        self.assertEqual(self._edit('Changed'), 403)

    def test_withdrawing_does_not_get_round_the_lock(self):
        self.seed_static_data()
        self._lock()
        status, data = self._json(
            'post', '/api/v1/forms/{}/responses/{}/withdraw'.format(self.paper_form_id, self.paper_id),
            self.author_headers)
        self.assertEqual(status, 200, data)
        self.assertEqual(self._edit('Changed'), 403)
        self.assertEqual(self._resubmit(), 403)

    def test_an_admin_unsubmit_reopens_the_paper(self):
        self.seed_static_data()
        self._lock()
        status, data = self._json(
            'patch', '/api/v1/forms/{}/responses/{}/admin-status?event_id={}'.format(
                self.paper_form_id, self.paper_id, self.event_id),
            self.admin_headers, {'is_submitted': False})
        self.assertEqual(status, 200, data)
        self.assertEqual(self._edit('Fixed the file'), 200)
        self.assertEqual(self._resubmit(), 200)

    def test_the_author_list_says_when_a_paper_is_locked(self):
        self.seed_static_data()
        self._lock()
        status, data = self._json('get', '/api/v1/forms/{}/responses'.format(self.paper_form_id),
                                  self.author_headers)
        self.assertEqual(status, 200, data)
        self.assertTrue(data['responses'][0]['locked'])

    def test_validation(self):
        def error(value):
            return validate_decision_options({'decision_options': [
                {'status': 'ACCEPT_W_REVISION', 'reopens_for_author': value}]})

        self.assertIsNone(error(True))
        self.assertIsNone(error(False))
        self.assertIsNotNone(error('yes'))
        self.assertIsNotNone(error(1))

    def test_no_reopening_decision_means_no_lock(self):
        self.seed_static_data()
        self._lock(decisions=())
        status, data = self._json('get', '/api/v1/forms/{}/responses'.format(self.paper_form_id),
                                  self.author_headers)
        self.assertEqual(status, 200, data)
        self.assertFalse(data['responses'][0]['locked'])

    def test_an_unchanged_resubmission_locks_again(self):
        self.seed_static_data()
        self._lock()
        self._decide_later('ACCEPT_W_REVISION')
        self.assertEqual(self._resubmit(), 200)
        self.assertEqual(self._edit('Changed'), 403)

    def test_the_submit_reply_says_the_paper_is_locked(self):
        self.seed_static_data()
        self._lock()
        self._decide_later('ACCEPT_W_REVISION')
        self._edit('Revised')
        status, data = self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.paper_form_id, self.paper_id),
            self.author_headers)
        self.assertEqual(status, 200, data)
        self.assertTrue(data['locked'])

    def test_an_admin_unwithdraw_gives_an_open_draft(self):
        self.seed_static_data()
        self._lock()
        self._json('post', '/api/v1/forms/{}/responses/{}/withdraw'.format(self.paper_form_id, self.paper_id),
                   self.author_headers)
        status, data = self._json(
            'patch', '/api/v1/forms/{}/responses/{}/admin-status?event_id={}'.format(
                self.paper_form_id, self.paper_id, self.event_id),
            self.admin_headers, {'is_withdrawn': False})
        self.assertEqual(status, 200, data)
        self.assertEqual(self._edit('Fixed'), 200)
