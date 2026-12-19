"""The review-manager event role: manage reviews, tags and decisions for an
event's papers without being an event admin."""
import json

from app import db
from app.forms.models import (
    Form, FormTranslation, FormSection, FormQuestion, FormResponse, FormAnswer
)
from app.utils.testing import ApiTestCase


class ReviewManagerTest(ApiTestCase):

    def seed_static_data(self):
        # Ids are held as plain integers: ORM instances are detached once the
        # test issues requests, and re-reading attributes off them raises.
        event = self.add_event(key='MANAGER2025')
        event.uses_new_forms = True
        db.session.commit()
        self.event_id = event.id
        admin = self.add_user('admin@example.com', 'Event', 'Admin', password='pw')
        self.admin_id = admin.id
        self.add_event_role('admin', self.admin_id, self.event_id)

        manager = self.add_user('manager@example.com', 'Rev', 'Manager', password='pw')
        self.add_event_role('review-manager', manager.id, self.event_id)

        other_event = self.add_event(key='OTHERMANAGER2025')
        self.other_event_id = other_event.id
        other_manager = self.add_user('othermanager@example.com', 'Other', 'Manager', password='pw')
        self.add_event_role('review-manager', other_manager.id, self.other_event_id)

        reviewer = self.add_user('reviewer@example.com', 'Rev', 'Iewer', password='pw')
        self.reviewer_id = reviewer.id
        self.add_event_role('reviewer', reviewer.id, self.event_id)

        viewer = self.add_user('viewer@example.com', 'Form', 'Viewer', password='pw')
        self.add_event_role('form-viewer', viewer.id, self.event_id)

        applicant = self.add_user('applicant@example.com', 'Amina', 'Author', password='pw')
        self.applicant_id = applicant.id

        self.add_email_template('reviews-assigned')

        self.app_form_id = self._create_form('application', 'Papers')
        self.review_form_id = self._create_form(
            'review', 'Reviews', stage=1, linked_form_id=self.app_form_id,
            settings={'num_reviews_required': 1}
        )
        self.registration_form_id = self._create_form('registration', 'Registration')

        self.paper_id = self._add_response(self.app_form_id)
        self.registration_response_id = self._add_response(self.registration_form_id)
        self.tag_id = self.add_tag(event_id=self.event_id).id

        self.admin_headers = self.get_auth_header_for('admin@example.com', 'pw')
        self.manager_headers = self.get_auth_header_for('manager@example.com', 'pw')
        self.other_manager_headers = self.get_auth_header_for('othermanager@example.com', 'pw')
        self.reviewer_headers = self.get_auth_header_for('reviewer@example.com', 'pw')
        self.viewer_headers = self.get_auth_header_for('viewer@example.com', 'pw')

    def _create_form(self, form_type, name, stage=None, linked_form_id=None, settings=None):
        form = Form(
            event_id=self.event_id, created_by_user_id=self.admin_id,
            form_type=form_type, stage=stage, linked_form_id=linked_form_id,
            settings=settings, is_open=True, multiple_responses=form_type == 'review'
        )
        db.session.add(form)
        db.session.flush()
        db.session.add(FormTranslation(form_id=form.id, language='en', name=name))
        section = FormSection(form_id=form.id, order=1)
        db.session.add(section)
        db.session.flush()
        question = FormQuestion(
            form_id=form.id, section_id=section.id, order=1,
            question_type='short-text', is_required=False
        )
        db.session.add(question)
        db.session.commit()
        return form.id

    def _add_response(self, form_id):
        response = FormResponse(form_id=form_id, user_id=self.applicant_id)
        response.is_submitted = True
        db.session.add(response)
        db.session.flush()
        question = db.session.query(FormQuestion).filter_by(form_id=form_id).first()
        db.session.add(FormAnswer(
            response_id=response.id, question_id=question.id, value='Confidential'
        ))
        db.session.commit()
        return response.id

    def _get(self, url, headers):
        return self.app.get(url, headers=headers)

    def _assign_reviewer(self, headers):
        return self.app.post(
            f'/api/v1/forms/{self.app_form_id}/responses/{self.paper_id}/reviews'
            f'?event_id={self.event_id}',
            headers=headers,
            data=json.dumps({'reviewer_email': 'reviewer@example.com'}),
            content_type='application/json'
        )

    def _post_outcome(self, headers, event_id=None):
        return self.app.post(
            '/api/v1/outcome', headers=headers,
            data={'event_id': event_id or self.event_id, 'user_id': self.applicant_id,
                  'outcome': 'ACCEPT_W_REVISION'}
        )

    # ------------------------------------------------------------------
    # What a review manager can do
    # ------------------------------------------------------------------

    def test_manager_can_read_papers_and_reviews(self):
        self.seed_static_data()
        for form_id in (self.app_form_id, self.review_form_id):
            for path in ('responses/admin', 'responses/stats', 'responses/export'):
                response = self._get(
                    f'/api/v1/forms/{form_id}/{path}?event_id={self.event_id}&format=csv',
                    self.manager_headers
                )
                self.assertEqual(response.status_code, 200, (form_id, path))

        response = self._get(
            f'/api/v1/forms/{self.app_form_id}/responses/{self.paper_id}/admin'
            f'?event_id={self.event_id}',
            self.manager_headers
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['answers'][0]['value'], 'Confidential')

        response = self._get(
            f'/api/v1/forms/{self.app_form_id}/structure?include_inactive=true',
            self.manager_headers
        )
        self.assertEqual(response.status_code, 200)

    def test_manager_sees_only_application_and_review_forms_in_summary(self):
        self.seed_static_data()
        response = self._get(
            f'/api/v1/form-responses-summary?event_id={self.event_id}', self.manager_headers
        )
        self.assertEqual(response.status_code, 200)
        form_ids = {form['id'] for form in json.loads(response.data)['forms']}
        self.assertEqual(form_ids, {self.app_form_id, self.review_form_id})

        # An event admin still sees every form.
        response = self._get(
            f'/api/v1/form-responses-summary?event_id={self.event_id}', self.admin_headers
        )
        form_ids = {form['id'] for form in json.loads(response.data)['forms']}
        self.assertIn(self.registration_form_id, form_ids)

    def test_manager_can_assign_reviewers_and_read_reviews(self):
        self.seed_static_data()
        self.assertEqual(self._assign_reviewer(self.manager_headers).status_code, 201)

        response = self._get(
            f'/api/v1/forms/{self.app_form_id}/responses/{self.paper_id}/reviews'
            f'?event_id={self.event_id}',
            self.manager_headers
        )
        self.assertEqual(response.status_code, 200)

        response = self._get(
            f'/api/v1/forms/{self.review_form_id}/review-assignments?event_id={self.event_id}',
            self.manager_headers
        )
        self.assertEqual(response.status_code, 200)

        response = self.app.post(
            f'/api/v1/forms/{self.review_form_id}/review-assignments?event_id={self.event_id}',
            headers=self.manager_headers,
            data=json.dumps({'reviewer_user_email': 'reviewer@example.com', 'num_reviews': 1}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 201)

    def test_manager_can_use_review_dashboard_and_summary(self):
        self.seed_static_data()
        for path in (
            f'/api/v1/forms/{self.review_form_id}/review-dashboard',
            f'/api/v1/forms/{self.review_form_id}/review-dashboard/applications',
            f'/api/v1/forms/{self.review_form_id}/review-dashboard/reviews',
            f'/api/v1/forms/{self.review_form_id}/review-summary',
            '/api/v1/review-stages',
        ):
            sep = '&' if '?' in path else '?'
            response = self._get(f'{path}{sep}event_id={self.event_id}', self.manager_headers)
            self.assertEqual(response.status_code, 200, path)

    def test_manager_can_tag_papers(self):
        self.seed_static_data()
        response = self._get(f'/api/v1/tags?event_id={self.event_id}&language=en',
                             self.manager_headers)
        self.assertEqual(response.status_code, 200)

        url = (f'/api/v1/forms/{self.app_form_id}/responses/{self.paper_id}/tags'
               f'?event_id={self.event_id}')
        body = json.dumps({'tag_id': self.tag_id})
        response = self.app.post(url, headers=self.manager_headers, data=body,
                                 content_type='application/json')
        self.assertEqual(response.status_code, 201)
        response = self.app.delete(url, headers=self.manager_headers, data=body,
                                   content_type='application/json')
        self.assertEqual(response.status_code, 200)

    def test_manager_can_set_reviewer_tags(self):
        self.seed_static_data()
        body = json.dumps({'reviewer_user_id': self.reviewer_id, 'tag_id': self.tag_id})
        url = f'/api/v1/reviewertag?event_id={self.event_id}'
        response = self.app.post(url, headers=self.manager_headers, data=body,
                                 content_type='application/json')
        self.assertEqual(response.status_code, 201)
        response = self.app.delete(url, headers=self.manager_headers, data=body,
                                   content_type='application/json')
        self.assertEqual(response.status_code, 200)
        response = self.app.post(url, headers=self.reviewer_headers, data=body,
                                 content_type='application/json')
        self.assertEqual(response.status_code, 403)
        response = self.app.post(url, headers=self.other_manager_headers, data=body,
                                 content_type='application/json')
        self.assertEqual(response.status_code, 403)
        # Only reviewers of the event can be given reviewer tags.
        response = self.app.post(
            url, headers=self.manager_headers, content_type='application/json',
            data=json.dumps({'reviewer_user_id': self.applicant_id, 'tag_id': self.tag_id}))
        self.assertEqual(response.status_code, 403)

    def test_manager_can_record_and_read_a_decision(self):
        self.seed_static_data()
        self.assertEqual(self._post_outcome(self.manager_headers).status_code, 201)
        response = self._get(
            f'/api/v1/outcome?event_id={self.event_id}&user_id={self.applicant_id}',
            self.manager_headers
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['status'], 'ACCEPT_W_REVISION')

    # ------------------------------------------------------------------
    # What a review manager cannot do
    # ------------------------------------------------------------------

    def test_manager_cannot_read_other_forms(self):
        self.seed_static_data()
        for path in (
            f'/api/v1/forms/{self.registration_form_id}/responses/admin',
            f'/api/v1/forms/{self.registration_form_id}/responses/stats',
            f'/api/v1/forms/{self.registration_form_id}/responses/export',
            f'/api/v1/forms/{self.registration_form_id}/responses/'
            f'{self.registration_response_id}/admin',
        ):
            response = self._get(f'{path}?event_id={self.event_id}&format=csv',
                                 self.manager_headers)
            self.assertEqual(response.status_code, 403, path)

    def test_manager_gets_no_admin_view_of_other_forms_structure(self):
        self.seed_static_data()
        db.session.query(FormQuestion).filter_by(
            form_id=self.registration_form_id).update({'is_active': False})
        db.session.commit()
        response = self._get(
            f'/api/v1/forms/{self.registration_form_id}/structure?include_inactive=true',
            self.manager_headers
        )
        self.assertEqual(response.status_code, 200)
        questions = [q for s in json.loads(response.data)['sections'] for q in s['questions']]
        self.assertEqual(questions, [])

    def test_manager_cannot_tag_other_forms_responses(self):
        self.seed_static_data()
        response = self.app.post(
            f'/api/v1/forms/{self.registration_form_id}/responses/'
            f'{self.registration_response_id}/tags?event_id={self.event_id}',
            headers=self.manager_headers, data=json.dumps({'tag_id': self.tag_id}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 403)

    def test_form_viewer_still_reads_every_form(self):
        self.seed_static_data()
        response = self._get(
            f'/api/v1/forms/{self.registration_form_id}/responses/admin?event_id={self.event_id}',
            self.viewer_headers
        )
        self.assertEqual(response.status_code, 200)
        response = self._get(
            f'/api/v1/form-responses-summary?event_id={self.event_id}', self.viewer_headers
        )
        form_ids = {form['id'] for form in json.loads(response.data)['forms']}
        self.assertIn(self.registration_form_id, form_ids)
        # The reviewing and decision endpoints stay closed to form-viewers.
        self.assertEqual(self._assign_reviewer(self.viewer_headers).status_code, 403)
        self.assertEqual(self._post_outcome(self.viewer_headers).status_code, 403)

    def test_manager_cannot_change_the_event_or_its_forms(self):
        self.seed_static_data()
        response = self.app.put(
            '/api/v1/review-stages', headers=self.manager_headers,
            data=json.dumps({'event_id': self.event_id, 'stage': 1}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 403)

        response = self._get(f'/api/v1/forms?event_id={self.event_id}', self.manager_headers)
        self.assertEqual(response.status_code, 403)
        response = self._get(f'/api/v1/forms/{self.app_form_id}', self.manager_headers)
        self.assertEqual(response.status_code, 403)
        response = self.app.put(
            f'/api/v1/forms/{self.app_form_id}/structure', headers=self.manager_headers,
            data=json.dumps({'sections': []}), content_type='application/json'
        )
        self.assertEqual(response.status_code, 403)
        response = self._get(f'/api/v1/form-config?event_id={self.event_id}', self.manager_headers)
        self.assertEqual(response.status_code, 403)

        response = self.app.post(
            '/api/v1/tag', headers=self.manager_headers,
            data=json.dumps({'event_id': self.event_id, 'tag_type': 'RESPONSE',
                             'name': {'en': 'New'}, 'description': {'en': 'New'}}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 403)

    def test_manager_cannot_delete_or_change_status_of_responses(self):
        self.seed_static_data()
        url = f'/api/v1/forms/{self.app_form_id}/responses/{self.paper_id}'
        response = self.app.delete(f'{url}/admin?event_id={self.event_id}',
                                   headers=self.manager_headers)
        self.assertEqual(response.status_code, 403)
        response = self.app.patch(
            f'{url}/admin-status?event_id={self.event_id}', headers=self.manager_headers,
            data=json.dumps({'is_submitted': False}), content_type='application/json'
        )
        self.assertEqual(response.status_code, 403)
        self.assertTrue(db.session.query(FormResponse).get(self.paper_id).is_submitted)

    def test_manager_cannot_list_all_outcomes(self):
        self.seed_static_data()
        response = self._get(f'/api/v1/outcome-list?event_id={self.event_id}',
                             self.manager_headers)
        self.assertEqual(response.status_code, 403)

    def test_manager_of_another_event_is_refused(self):
        self.seed_static_data()
        self.assertEqual(self._assign_reviewer(self.other_manager_headers).status_code, 403)
        self.assertEqual(self._post_outcome(self.other_manager_headers).status_code, 403)
        response = self._get(
            f'/api/v1/forms/{self.app_form_id}/responses/admin?event_id={self.event_id}',
            self.other_manager_headers
        )
        self.assertEqual(response.status_code, 403)
        # Naming their own event doesn't reach this event's forms either.
        response = self._get(
            f'/api/v1/forms/{self.app_form_id}/responses/admin?event_id={self.other_event_id}',
            self.other_manager_headers
        )
        self.assertEqual(response.status_code, 403)
        response = self.app.post(
            f'/api/v1/forms/{self.app_form_id}/responses/{self.paper_id}/tags'
            f'?event_id={self.other_event_id}',
            headers=self.other_manager_headers, data=json.dumps({'tag_id': self.tag_id}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 404)
        response = self.app.post(
            f'/api/v1/forms/{self.review_form_id}/review-assignments'
            f'?event_id={self.other_event_id}',
            headers=self.other_manager_headers,
            data=json.dumps({'reviewer_user_email': 'reviewer@example.com', 'num_reviews': 1}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 404)

    def test_reviewer_without_the_role_is_refused(self):
        self.seed_static_data()
        self.assertEqual(self._assign_reviewer(self.reviewer_headers).status_code, 403)
        self.assertEqual(self._post_outcome(self.reviewer_headers).status_code, 403)
        response = self._get(
            f'/api/v1/forms/{self.review_form_id}/review-dashboard?event_id={self.event_id}',
            self.reviewer_headers
        )
        self.assertEqual(response.status_code, 403)

    def test_event_admin_keeps_access(self):
        self.seed_static_data()
        response = self._assign_reviewer(self.admin_headers)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self._post_outcome(self.admin_headers).status_code, 201)
        response = self._get(
            f'/api/v1/forms/{self.registration_form_id}/responses/admin?event_id={self.event_id}',
            self.admin_headers
        )
        self.assertEqual(response.status_code, 200)
