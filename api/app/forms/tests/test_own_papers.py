"""A review manager takes no part in the review of their own paper."""
import json

from app import db
from app.forms.decision_options import option
from app.forms.models import Form, FormResponse, FormResponseTag
from app.forms.tests.test_new_form_system import NewFormSystemTestCase
from app.outbox.models import OutboxMessage
from app.outcome.models import Outcome


class OwnPaperTest(NewFormSystemTestCase):

    def setUp(self):
        super().setUp()
        manager = self.add_user('manager@test.com', 'Mona', 'Manager')
        second_manager = self.add_user('manager2@test.com', 'Second', 'Manager')
        self.add_event_role('review-manager', manager.id, self.event_id)
        self.add_event_role('review-manager', second_manager.id, self.event_id)
        self.manager_id = manager.id
        self.tag_id = self.add_tag(event_id=self.event_id).id
        self.app_form.settings = {'decision_options': [option('REJECTED', final=True)]}
        db.session.commit()

        # The manager and an ordinary applicant each have a paper, and the
        # reviewer is assigned to both.
        self.own_paper_id = self._application(self.manager_id, title='The manager paper')
        self.other_paper_id = self._application(self.applicant_id, title='Another paper')
        self.review_of_own_id = self._response(
            self.review_form_id, self.reviewer_id, {self.score_q_id: '4'},
            linked_response_id=self.own_paper_id)
        self.review_of_other_id = self._response(
            self.review_form_id, self.reviewer_id, {self.score_q_id: '2'},
            linked_response_id=self.other_paper_id)

    def _url(self, path, form_id=None):
        return '/api/v1/forms/{}/{}?event_id={}'.format(form_id or self.app_form_id, path, self.event_id)

    def _reviewers(self, paper_id, email):
        return self._json('get', self._url('responses/{}/reviews'.format(paper_id)), email)

    def _assign(self, paper_id, email, reviewer_email='applicant2@test.com'):
        return self._json('post', self._url('responses/{}/reviews'.format(paper_id)), email,
                          {'reviewer_email': reviewer_email})

    def _decide(self, email, user_id, paper_id=None):
        data = {'event_id': self.event_id, 'user_id': user_id, 'outcome': 'REJECTED', 'notify': 'false'}
        if paper_id is not None:
            data['response_id'] = paper_id
        return self.app.post('/api/v1/outcome', headers=self.get_auth_header_for(email), data=data)

    # --- the reviewers of a paper ----------------------------------------

    def test_manager_cannot_see_who_reviews_their_own_paper(self):
        response, data = self._reviewers(self.own_paper_id, 'manager@test.com')
        self.assertEqual(response.status_code, 403)
        self.assertNotIn('reviewer@test.com', json.dumps(data))

    def test_manager_sees_the_reviewers_of_other_papers(self):
        response, data = self._reviewers(self.other_paper_id, 'manager@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([r['email'] for r in data], ['reviewer@test.com'])

    def test_another_manager_and_an_admin_see_the_reviewers(self):
        for email in ('manager2@test.com', 'admin@test.com'):
            response, data = self._reviewers(self.own_paper_id, email)
            self.assertEqual(response.status_code, 200, email)
            self.assertEqual(len(data), 1, email)

    def test_manager_cannot_assign_or_remove_reviewers_of_their_own_paper(self):
        response, _ = self._assign(self.own_paper_id, 'manager@test.com')
        self.assertEqual(response.status_code, 403)
        response, _ = self._json('delete', self._url('responses/{}/reviews'.format(self.own_paper_id)),
                                 'manager@test.com', {'reviewer_user_id': self.reviewer_id})
        self.assertEqual(response.status_code, 403)
        self.assertIsNotNone(db.session.query(FormResponse).get(self.review_of_own_id))

    def test_another_manager_assigns_reviewers_to_it(self):
        response, _ = self._assign(self.own_paper_id, 'manager2@test.com')
        self.assertEqual(response.status_code, 201)

    def test_an_admin_is_not_held_to_the_rule(self):
        admin_paper_id = self._application(self.admin_id, title='The admin paper')
        response, _ = self._assign(admin_paper_id, 'admin@test.com')
        self.assertEqual(response.status_code, 201)

    # --- the stored versions of a review ---------------------------------

    def _review_versions(self, review_id, email, files_of=None):
        path = 'responses/{}/versions'.format(review_id)
        if files_of is not None:
            path += '/{}/files'.format(files_of)
        response = self.app.get('/api/v1/forms/{}/{}'.format(self.review_form_id, path),
                                headers=self.get_auth_header_for(email))
        return response.status_code

    def test_manager_cannot_read_the_versions_of_reviews_of_their_own_paper(self):
        # Not found rather than forbidden, so the id doesn't say it is a review
        # of their paper.
        self.assertEqual(self._review_versions(self.review_of_own_id, 'manager@test.com'), 404)
        self.assertEqual(self._review_versions(self.review_of_own_id, 'manager@test.com', files_of=1), 404)

        self.assertEqual(self._review_versions(self.review_of_other_id, 'manager@test.com'), 200)
        for email in ('manager2@test.com', 'admin@test.com', 'reviewer@test.com'):
            self.assertEqual(self._review_versions(self.review_of_own_id, email), 200, email)

    # --- tags and decisions ----------------------------------------------

    def test_manager_cannot_tag_their_own_paper(self):
        url = self._url('responses/{}/tags'.format(self.own_paper_id))
        response, _ = self._json('post', url, 'manager@test.com', {'tag_id': self.tag_id})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(db.session.query(FormResponseTag).count(), 0)

        response, _ = self._json('post', self._url('responses/{}/tags'.format(self.other_paper_id)),
                                 'manager@test.com', {'tag_id': self.tag_id})
        self.assertEqual(response.status_code, 201)

    def test_manager_cannot_tag_a_review_of_their_own_paper(self):
        url = self._url('responses/{}/tags'.format(self.review_of_own_id), self.review_form_id)
        response, _ = self._json('post', url, 'manager@test.com', {'tag_id': self.tag_id})
        self.assertEqual(response.status_code, 404)
        response, _ = self._json('delete', url, 'manager@test.com', {'tag_id': self.tag_id})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(db.session.query(FormResponseTag).count(), 0)

        response, _ = self._json('post', url, 'manager2@test.com', {'tag_id': self.tag_id})
        self.assertEqual(response.status_code, 201)

    # --- counts ----------------------------------------------------------

    def test_review_counts_leave_out_reviews_of_their_own_paper(self):
        def counts(email):
            _, stats = self._json('get', self._url('responses/stats', self.review_form_id), email)
            _, summary = self._json(
                'get', '/api/v1/form-responses-summary?event_id={}'.format(self.event_id), email)
            review = [f for f in summary['forms'] if f['id'] == self.review_form_id][0]
            return stats['total'], review['response_count']

        self.assertEqual(counts('manager@test.com'), (1, 1))
        self.assertEqual(counts('manager2@test.com'), (2, 2))

    # --- linked responses ------------------------------------------------

    def test_a_response_can_only_link_to_its_forms_linked_form(self):
        # Review forms take no responses through this endpoint, but a generic
        # form does, and has no linked form.
        generic_id = self._form(None, 'Generic', multiple_responses=True).id
        db.session.commit()
        before = db.session.query(FormResponse).count()
        for linked_id in (self.review_of_own_id, self.own_paper_id, 999999):
            response, _ = self._json(
                'post', '/api/v1/forms/{}/responses'.format(generic_id), 'manager@test.com',
                {'answers': [], 'linked_response_id': linked_id})
            self.assertEqual(response.status_code, 400, linked_id)
        self.assertEqual(db.session.query(FormResponse).count(), before)

    def test_manager_cannot_decide_their_own_paper(self):
        for paper_id in (self.own_paper_id, None):
            response = self._decide('manager@test.com', self.manager_id, paper_id)
            self.assertEqual(response.status_code, 403, paper_id)
        self.assertEqual(db.session.query(Outcome).count(), 0)

    def test_manager_decides_other_papers_and_another_manager_decides_theirs(self):
        response = self._decide('manager@test.com', self.applicant_id, self.other_paper_id)
        self.assertEqual(response.status_code, 201)
        response = self._decide('manager2@test.com', self.manager_id, self.own_paper_id)
        self.assertEqual(response.status_code, 201)

    # --- lists and figures -----------------------------------------------

    def test_bulk_assignment_skips_their_own_paper(self):
        response, data = self._json('post', self._url('review-assignments', self.review_form_id),
                                    'manager@test.com',
                                    {'reviewer_user_email': 'applicant2@test.com', 'num_reviews': 5})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(data['reviews_assigned'], 1)
        assigned = db.session.query(FormResponse).filter_by(
            form_id=self.review_form_id, user_id=self.applicant2_id).all()
        self.assertEqual([r.linked_response_id for r in assigned], [self.other_paper_id])

    def test_bulk_removal_leaves_the_reviews_of_their_own_paper(self):
        unstarted_own = self._response(self.review_form_id, self.applicant2_id,
                                       linked_response_id=self.own_paper_id)
        unstarted_other = self._response(self.review_form_id, self.applicant2_id,
                                         linked_response_id=self.other_paper_id)
        response, data = self._json('delete', self._url('review-assignments', self.review_form_id),
                                    'manager@test.com',
                                    {'reviewer_user_email': 'applicant2@test.com', 'num_reviews': 5})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['num_deleted'], 1)
        self.assertIsNotNone(db.session.query(FormResponse).get(unstarted_own))
        self.assertIsNone(db.session.query(FormResponse).get(unstarted_other))

    def test_reviewer_workloads_leave_out_reviews_of_their_own_paper(self):
        def allocated(email):
            _, data = self._json('get', self._url('review-assignments', self.review_form_id), email)
            return {row['email']: row['reviews_allocated'] for row in data}['reviewer@test.com']

        self.assertEqual(allocated('manager@test.com'), 1)
        self.assertEqual(allocated('manager2@test.com'), 2)

    def test_unallocated_count_leaves_out_their_own_paper(self):
        def unallocated(email):
            _, data = self._json('get', self._url('review-summary', self.review_form_id), email)
            return data['reviews_unallocated']

        # Two reviews are required per paper and each paper has one.
        self.assertEqual(unallocated('manager@test.com'), 1)
        self.assertEqual(unallocated('manager2@test.com'), 2)

    def test_review_dashboard_leaves_out_their_own_paper(self):
        _, summary = self._json('get', self._url('review-dashboard', self.review_form_id), 'manager@test.com')
        self.assertEqual(summary['counts']['applications'], 1)
        self.assertEqual(summary['counts']['reviews_assigned'], 1)

        _, applications = self._json('get', self._url('review-dashboard/applications', self.review_form_id),
                                     'manager@test.com')
        self.assertEqual([a['application_response_id'] for a in applications['applications']],
                         [self.other_paper_id])

        _, reviews = self._json('get', self._url('review-dashboard/reviews', self.review_form_id),
                                'manager@test.com')
        self.assertEqual([r['application_response_id'] for r in reviews['reviews']], [self.other_paper_id])

        _, summary = self._json('get', self._url('review-dashboard', self.review_form_id), 'manager2@test.com')
        self.assertEqual(summary['counts']['applications'], 2)

    def test_review_list_and_export_leave_out_reviews_of_their_own_paper(self):
        _, listed = self._json('get', self._url('responses/admin', self.review_form_id), 'manager@test.com')
        self.assertEqual([r['id'] for r in listed['responses']], [self.review_of_other_id])

        export = self.app.get(self._url('responses/export', self.review_form_id) + '&format=csv',
                              headers=self.get_auth_header_for('manager@test.com'))
        self.assertEqual(export.status_code, 200)
        rows = [line for line in export.data.decode('utf-8-sig').splitlines() if line.strip()]
        self.assertEqual(len(rows), 2)

        _, listed = self._json('get', self._url('responses/admin', self.review_form_id), 'manager2@test.com')
        self.assertEqual(len(listed['responses']), 2)

    def test_manager_cannot_open_a_review_of_their_own_paper(self):
        response, _ = self._json(
            'get', self._url('responses/{}/admin'.format(self.review_of_own_id), self.review_form_id),
            'manager@test.com')
        self.assertEqual(response.status_code, 404)
        response, _ = self._json(
            'get', self._url('responses/{}/admin'.format(self.review_of_other_id), self.review_form_id),
            'manager@test.com')
        self.assertEqual(response.status_code, 200)

    def test_manager_still_reads_their_own_paper(self):
        response, data = self._json('get', self._url('responses/{}/admin'.format(self.own_paper_id)),
                                    'manager@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['id'], self.own_paper_id)
        _, listed = self._json('get', self._url('responses/admin'), 'manager@test.com')
        self.assertEqual(len(listed['responses']), 2)

    # --- staff emails ----------------------------------------------------

    def _submit_review(self, review_id):
        review_form = db.session.query(Form).get(self.review_form_id)
        review_form.settings = dict(review_form.settings or {}, notify_roles_on_submit=['review-manager'])
        db.session.commit()
        response, _ = self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.review_form_id, review_id),
            'reviewer@test.com')
        self.assertEqual(response.status_code, 200)
        return sorted(m.recipient for m in db.session.query(OutboxMessage).filter_by(
            channel='email', template_key='response-submitted-staff'))

    def test_a_review_of_their_own_paper_is_not_announced_to_them(self):
        self.assertEqual(self._submit_review(self.review_of_own_id), ['manager2@test.com'])

    def test_a_review_of_another_paper_is_announced_to_them(self):
        self.assertEqual(self._submit_review(self.review_of_other_id),
                         ['manager2@test.com', 'manager@test.com'])
