"""Decisions per paper: /api/v1/outcome with response_id, and papers whose
decision closes them leaving the review queues and counts."""
from app import db
from app.forms.decision_options import option
from app.forms.models import Form, FormResponse
from app.forms.tests.test_review_rounds import ReviewRoundsTestCase
from app.outcome.models import Outcome


class PaperDecisionTestCase(ReviewRoundsTestCase):

    def _decide(self, status, response_id=None, user_id=None, event_id=None):
        params = 'event_id={}&user_id={}&outcome={}'.format(
            event_id or self.event_id, user_id or self.author_id, status)
        if response_id is not None:
            params += '&response_id={}'.format(response_id)
        response = self.app.post('/api/v1/outcome?' + params, headers=self.admin_headers)
        return response.status_code

    def _decision(self, response_id=None):
        url = '/api/v1/outcome?event_id={}&user_id={}'.format(self.event_id, self.author_id)
        if response_id is not None:
            url += '&response_id={}'.format(response_id)
        return self._json('get', url, self.admin_headers)


class PaperDecisionTest(PaperDecisionTestCase):

    def test_a_decision_is_linked_to_the_paper_and_its_version(self):
        self.seed_static_data()
        self._revise_paper('Second title')

        self.assertEqual(self._decide('ACCEPT_W_REVISION', self.paper_id), 201)

        outcome = db.session.query(Outcome).filter_by(user_id=self.author_id).one()
        self.assertEqual(outcome.form_response_id, self.paper_id)
        self.assertEqual(outcome.form_response_version, 2)
        status, data = self._decision(self.paper_id)
        self.assertEqual(status, 200)
        self.assertEqual(data['status'], 'ACCEPT_W_REVISION')
        self.assertEqual(data['form_response_version'], 2)

    def test_two_papers_by_one_author_have_their_own_decisions(self):
        self.seed_static_data()
        second_paper = self._submit_paper('Another paper')

        self._decide('REJECTED', self.paper_id)
        self._decide('ACCEPT_W_REVISION', second_paper)

        self.assertEqual(self._decision(self.paper_id)[1]['status'], 'REJECTED')
        self.assertEqual(self._decision(second_paper)[1]['status'], 'ACCEPT_W_REVISION')
        # The person's latest decision is still the newest one, as before.
        self.assertEqual(self._decision()[1]['status'], 'ACCEPT_W_REVISION')

    def test_a_paper_without_a_decision_has_none(self):
        self.seed_static_data()
        self._decide('REJECTED')  # On the person, not the paper.
        status, _ = self._decision(self.paper_id)
        self.assertEqual(status, 404)

    def test_the_response_must_be_the_persons_paper_in_this_event(self):
        self.seed_static_data()
        other = self.add_user('other@example.com', 'Otto', 'Other', password='pw')
        other_id = other.id
        self.assertEqual(self._decide('REJECTED', self.paper_id, user_id=other_id), 400)

        review_form = db.session.query(Form).get(self.review_form_id)
        review = FormResponse(form_id=review_form.id, user_id=self.author_id)
        db.session.add(review)
        db.session.commit()
        self.assertEqual(self._decide('REJECTED', review.id), 400)

        other_event = self.add_event(key='OTHERROUNDS2026', uses_new_forms=True)
        other_event_id = other_event.id
        self.add_event_role('admin', db.session.query(Form).get(self.paper_form_id).created_by_user_id,
                            other_event_id)
        self.assertEqual(self._decide('REJECTED', self.paper_id, event_id=other_event_id), 400)

        self.assertEqual(self._decide('REJECTED', 999999), 400)
        status, _ = self._json('get', '/api/v1/outcome?event_id={}&user_id={}&response_id={}'.format(
            self.event_id, other_id, self.paper_id), self.admin_headers)
        self.assertEqual(status, 400)
        self.assertEqual(db.session.query(Outcome).count(), 0)

    def test_no_decision_on_a_draft_or_withdrawn_paper(self):
        self.seed_static_data()
        paper = db.session.query(FormResponse).get(self.paper_id)
        paper.is_submitted = False
        paper.is_withdrawn = True
        db.session.commit()
        self.assertEqual(self._decide('ACCEPTED', self.paper_id), 400)
        # Its earlier decision, if any, can still be read.
        status, _ = self._decision(self.paper_id)
        self.assertEqual(status, 404)

    def test_the_persons_latest_flag_moves_to_the_newest_decision(self):
        self.seed_static_data()
        second_paper = self._submit_paper('Another paper')
        self._decide('REJECTED', self.paper_id)
        self._decide('ACCEPT_W_REVISION', second_paper)
        latest = {o.form_response_id: o.latest for o in db.session.query(Outcome).all()}
        self.assertEqual(latest, {self.paper_id: False, second_paper: True})


class ClosedPapersTest(PaperDecisionTestCase):
    """With review rounds on, an accepted or rejected paper needs no more reviews."""

    REVIEW_EACH_VERSION = True

    def test_an_accepted_paper_leaves_queues_and_counts(self):
        self.seed_static_data()
        self.assertEqual(self._unallocated(), 1)
        status, data = self._assign()
        self.assertEqual(status, 201, data)
        self.assertEqual(len(self._queue(self.reviewer1_headers)['assignments']), 1)

        self._decide('ACCEPTED', self.paper_id)

        self.assertEqual(self._queue(self.reviewer1_headers)['assignments'], [])
        self.assertEqual(self._unallocated(), 0)
        status, data = self._bulk_assign('reviewer2@example.com')
        self.assertEqual(data['reviews_assigned'], 0)

    def test_a_revision_decision_keeps_the_paper_in_review(self):
        self.seed_static_data()
        self._assign()
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self.assertEqual(len(self._queue(self.reviewer1_headers)['assignments']), 1)

    def test_reject_with_encouragement_keeps_the_paper_in_review(self):
        self.seed_static_data()
        self._assign()
        self._decide('REJECT_W_ENCOURAGEMENT', self.paper_id)
        self.assertEqual(len(self._queue(self.reviewer1_headers)['assignments']), 1)

    def test_closing_is_per_paper(self):
        self.seed_static_data()
        second_paper = self._submit_paper('Another paper')
        self.assertEqual(self._unallocated(), 2)
        self._decide('ACCEPTED', self.paper_id)
        self.assertEqual(self._unallocated(), 1)
        self.assertEqual(self._dashboard_counts()['applications'], 1)
        status, data = self._bulk_assign('reviewer2@example.com')
        self.assertEqual(data['reviews_assigned'], 1)
        review = db.session.query(FormResponse).filter_by(form_id=self.review_form_id).one()
        self.assertEqual(review.linked_response_id, second_paper)

    def test_a_later_decision_reopens_the_paper(self):
        self.seed_static_data()
        self._decide('REJECTED', self.paper_id)
        self.assertEqual(self._unallocated(), 0)
        self._decide('REJECT_W_ENCOURAGEMENT', self.paper_id)
        self.assertEqual(self._unallocated(), 1)

    def test_the_paper_form_says_which_decisions_close_a_paper(self):
        self.seed_static_data()
        form = db.session.query(Form).get(self.paper_form_id)
        form.settings = {'decision_options': [option('ACCEPTED'), option('WAITLIST', final=True)]}
        db.session.commit()
        self._decide('ACCEPTED', self.paper_id)
        self.assertEqual(self._unallocated(), 1)
        self._decide('WAITLIST', self.paper_id)
        self.assertEqual(self._unallocated(), 0)

    def test_the_editor_can_still_remove_a_reviewer_from_a_closed_paper(self):
        self.seed_static_data()
        self._assign()
        self._decide('ACCEPTED', self.paper_id)
        reviewer_id = self._reviews_of_paper()[0]['reviewer_user_id']
        status, data = self._json(
            'delete',
            '/api/v1/forms/{}/responses/{}/reviews?event_id={}'.format(
                self.paper_form_id, self.paper_id, self.event_id),
            self.admin_headers, {'reviewer_user_id': reviewer_id})
        self.assertEqual(status, 200, data)


class ClosedPapersRoundsOffTest(PaperDecisionTestCase):
    """Without review rounds, a decision changes nothing about reviewing."""

    REVIEW_EACH_VERSION = False

    def test_an_accepted_paper_stays_in_the_queue(self):
        self.seed_static_data()
        self._assign()
        self._decide('ACCEPTED', self.paper_id)
        self.assertEqual(len(self._queue(self.reviewer1_headers)['assignments']), 1)
        self.assertEqual(self._unallocated(), 0)
