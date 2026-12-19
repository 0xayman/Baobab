"""Reading a response's earlier versions: GET .../responses/<id>/versions."""
import json
from datetime import datetime

from app import db
from app.forms.models import (
    Form, FormSection, FormQuestion, FormQuestionTranslation, FormResponse, FormResponseVersion
)
from app.utils.testing import ApiTestCase


class FormResponseVersionViewTest(ApiTestCase):

    def seed_static_data(self):
        # Ids are held as plain integers: ORM instances are detached once the
        # test issues requests, and re-reading attributes off them raises.
        event = self.add_event(key='VERSIONVIEW2026')
        self.event_id = event.id
        admin = self.add_user('admin@example.com', 'Event', 'Admin', password='pw')
        self.admin_id = admin.id
        self.add_event_role('admin', self.admin_id, self.event_id)

        viewer = self.add_user('viewer@example.com', 'Form', 'Viewer', password='pw')
        self.add_event_role('form-viewer', viewer.id, self.event_id)

        manager = self.add_user('manager@example.com', 'Rev', 'Manager', password='pw')
        self.add_event_role('review-manager', manager.id, self.event_id)

        author = self.add_user('author@example.com', 'Ada', 'Author', password='pw')
        self.author_id = author.id
        self.add_user('other@example.com', 'Otto', 'Other', password='pw')

        other_event = self.add_event(key='OTHERVERSIONVIEW2026')
        other_admin = self.add_user('otheradmin@example.com', 'Other', 'Admin', password='pw')
        self.add_event_role('admin', other_admin.id, other_event.id)

        self.form_id, self.question_id = self._create_form('application')
        self.other_form_id, _ = self._create_form('application')
        self.registration_form_id, _ = self._create_form('registration')
        self.review_form_id, review_question_id = self._create_form('review')

        response = FormResponse(form_id=self.form_id, user_id=self.author_id)
        response.is_submitted = True
        response.version = 2
        db.session.add(response)
        db.session.flush()
        db.session.add_all([
            FormResponseVersion(response.id, 1, datetime(2026, 10, 1),
                                [{'question_id': self.question_id, 'value': 'First title'}]),
            FormResponseVersion(response.id, 2, datetime(2026, 11, 1),
                                [{'question_id': self.question_id, 'value': 'Second title'}]),
        ])
        draft = FormResponse(form_id=self.form_id, user_id=self.author_id)
        registration = FormResponse(form_id=self.registration_form_id, user_id=self.author_id)
        review = FormResponse(form_id=self.review_form_id, user_id=self.admin_id,
                              linked_response_id=response.id)
        review.is_submitted = True
        review.version = 1
        db.session.add_all([draft, registration, review])
        db.session.flush()
        db.session.add(FormResponseVersion(review.id, 1, datetime(2026, 11, 2),
                                           [{'question_id': review_question_id, 'value': 'Good'}]))
        db.session.commit()
        self.review_id = review.id
        self.response_id = response.id
        self.draft_id = draft.id
        self.registration_response_id = registration.id

        self.headers = {
            email.split('@')[0]: self.get_auth_header_for(email, 'pw')
            for email in ('admin@example.com', 'viewer@example.com', 'manager@example.com',
                          'author@example.com',
                          'other@example.com', 'otheradmin@example.com')
        }

    def _create_form(self, form_type):
        form = Form(event_id=self.event_id, created_by_user_id=self.admin_id,
                    form_type=form_type, is_open=True, multiple_responses=True)
        db.session.add(form)
        db.session.flush()
        section = FormSection(form_id=form.id, order=1)
        db.session.add(section)
        db.session.flush()
        question = FormQuestion(form_id=form.id, section_id=section.id, order=1,
                                question_type='short-text', is_required=False)
        db.session.add(question)
        db.session.commit()
        return form.id, question.id

    def _versions(self, who, form_id=None, response_id=None):
        response = self.app.get(
            '/api/v1/forms/{}/responses/{}/versions'.format(
                form_id or self.form_id, response_id or self.response_id),
            headers=self.headers[who])
        return response.status_code, json.loads(response.data)

    def test_author_reads_their_versions_oldest_first(self):
        self.seed_static_data()
        status, data = self._versions('author')
        self.assertEqual(status, 200)
        self.assertEqual([v['version'] for v in data], [1, 2])
        self.assertEqual(data[0]['answers'],
                         [{'question_id': self.question_id, 'value': 'First title'}])
        self.assertEqual(data[1]['submitted_timestamp'], '2026-11-01T00:00:00')

    def test_versions_carry_the_questions_removed_since(self):
        self.seed_static_data()
        db.session.add(FormQuestionTranslation(self.question_id, 'en', 'Title'))
        db.session.commit()
        _, data = self._versions('author')
        self.assertEqual([v['removed_questions'] for v in data], [[], []])

        # The structure editor removes a question by marking it inactive.
        question = db.session.query(FormQuestion).get(self.question_id)
        question.is_active = False
        db.session.commit()

        status, data = self._versions('author')
        self.assertEqual(status, 200)
        removed = {'id': self.question_id, 'type': 'short-text', 'is_active': False,
                   'headline': {'en': 'Title'}, 'options': {'en': None}}
        self.assertEqual([v['removed_questions'] for v in data], [[removed], [removed]])
        # The answers themselves are as they were stored.
        self.assertEqual(data[0]['answers'], [{'question_id': self.question_id, 'value': 'First title'}])

    def test_admin_form_viewer_and_review_manager_read_versions(self):
        self.seed_static_data()
        for who in ('admin', 'viewer', 'manager'):
            status, data = self._versions(who)
            self.assertEqual(status, 200, who)
            self.assertEqual(len(data), 2, who)

    def test_draft_has_no_versions(self):
        self.seed_static_data()
        status, data = self._versions('author', response_id=self.draft_id)
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_other_users_are_refused(self):
        self.seed_static_data()
        for who in ('other', 'otheradmin'):
            status, _ = self._versions(who)
            self.assertEqual(status, 403, who)

    def test_review_manager_cannot_read_other_forms_versions(self):
        self.seed_static_data()
        status, _ = self._versions('manager', form_id=self.registration_form_id,
                                   response_id=self.registration_response_id)
        self.assertEqual(status, 403)
        # The owner can still read their own.
        status, _ = self._versions('author', form_id=self.registration_form_id,
                                   response_id=self.registration_response_id)
        self.assertEqual(status, 200)

    def test_review_manager_reads_review_versions(self):
        self.seed_static_data()
        status, data = self._versions('manager', form_id=self.review_form_id,
                                      response_id=self.review_id)
        self.assertEqual(status, 200)
        self.assertEqual(data[0]['answers'][0]['value'], 'Good')

    def test_requires_login(self):
        self.seed_static_data()
        response = self.app.get('/api/v1/forms/{}/responses/{}/versions'.format(
            self.form_id, self.response_id))
        self.assertEqual(response.status_code, 401)

    def test_unknown_response(self):
        self.seed_static_data()
        status, _ = self._versions('admin', response_id=999999)
        self.assertEqual(status, 404)

    def test_response_must_belong_to_the_form(self):
        self.seed_static_data()
        status, _ = self._versions('author', form_id=self.other_form_id)
        self.assertEqual(status, 404)
