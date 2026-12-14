"""Versions of a form response: one numbered snapshot per submission that
changed the answers."""
import json

from app import db
from app.forms.models import (
    Form, FormTranslation, FormSection, FormQuestion, FormQuestionTranslation,
    FormResponse, FormAnswer, FormResponseVersion
)
from app.utils.testing import ApiTestCase


class FormResponseVersionTest(ApiTestCase):

    def seed_static_data(self):
        # Ids are held as plain integers: ORM instances are detached once the
        # test issues requests, and re-reading attributes off them raises.
        event = self.add_event(key='VERSIONS2026')
        self.event_id = event.id
        admin = self.add_user('admin@example.com', 'Event', 'Admin', password='pw')
        self.admin_id = admin.id
        self.add_event_role('admin', self.admin_id, self.event_id)
        self.admin_headers = self.get_auth_header_for('admin@example.com', 'pw')

        author = self.add_user('author@example.com', 'Ada', 'Author', password='pw')
        self.author_id = author.id
        self.author_headers = self.get_auth_header_for('author@example.com', 'pw')

        # A generic form (no form_type) has no lifecycle emails or access rules.
        form = Form(event_id=self.event_id, created_by_user_id=self.admin_id, is_open=True)
        db.session.add(form)
        db.session.flush()
        db.session.add(FormTranslation(form_id=form.id, language='en', name='Paper'))
        section = FormSection(form_id=form.id, order=1)
        db.session.add(section)
        db.session.flush()
        title = FormQuestion(form_id=form.id, section_id=section.id, order=1,
                             question_type='short-text', is_required=True)
        notes = FormQuestion(form_id=form.id, section_id=section.id, order=2,
                             question_type='short-text', is_required=False)
        db.session.add_all([title, notes])
        db.session.commit()
        self.form_id = form.id
        self.title_id = title.id
        self.notes_id = notes.id

    def _json(self, method, url, headers, body=None):
        response = getattr(self.app, method)(
            url, data=json.dumps(body) if body is not None else None,
            headers=headers, content_type='application/json')
        return response.status_code, json.loads(response.data)

    def _start(self, title='First title'):
        status, data = self._json(
            'post', '/api/v1/forms/{}/responses'.format(self.form_id), self.author_headers,
            {'answers': [{'question_id': self.title_id, 'value': title}]})
        self.assertEqual(status, 201, data)
        return data['id']

    def _save(self, response_id, question_id, value):
        status, data = self._json(
            'put', '/api/v1/forms/{}/responses'.format(self.form_id), self.author_headers,
            {'response_id': response_id, 'answers': [{'question_id': question_id, 'value': value}]})
        self.assertEqual(status, 200, data)

    def _submit(self, response_id):
        status, data = self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.form_id, response_id),
            self.author_headers)
        self.assertEqual(status, 200, data)
        return data

    def _versions(self, response_id):
        db.session.expire_all()
        return (db.session.query(FormResponseVersion)
                .filter_by(form_response_id=response_id)
                .order_by(FormResponseVersion.version).all())

    def test_draft_has_no_version(self):
        self.seed_static_data()
        response_id = self._start()

        self.assertEqual(self._versions(response_id), [])
        self.assertEqual(db.session.query(FormResponse).get(response_id).version, 0)

    def test_first_submit_stores_version_1(self):
        self.seed_static_data()
        response_id = self._start()

        data = self._submit(response_id)

        self.assertEqual(data['version'], 1)
        versions = self._versions(response_id)
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0].version, 1)
        self.assertEqual(versions[0].answers,
                         [{'question_id': self.title_id, 'value': 'First title'}])
        self.assertIsNotNone(versions[0].submitted_timestamp)

    def test_resubmit_without_changes_keeps_the_version(self):
        self.seed_static_data()
        response_id = self._start()
        self._submit(response_id)

        data = self._submit(response_id)

        self.assertEqual(data['version'], 1)
        self.assertEqual(len(self._versions(response_id)), 1)

    def test_resubmit_with_changed_answers_stores_a_new_version(self):
        self.seed_static_data()
        response_id = self._start()
        self._submit(response_id)

        self._save(response_id, self.title_id, 'Revised title')
        data = self._submit(response_id)

        self.assertEqual(data['version'], 2)
        versions = self._versions(response_id)
        self.assertEqual([v.version for v in versions], [1, 2])
        self.assertEqual(versions[0].answers,
                         [{'question_id': self.title_id, 'value': 'First title'}])
        self.assertEqual(versions[1].answers,
                         [{'question_id': self.title_id, 'value': 'Revised title'}])

    def _add_question(self, question_type, options=None):
        title = db.session.query(FormQuestion).get(self.title_id)
        question = FormQuestion(form_id=self.form_id, section_id=title.section_id, order=3,
                                question_type=question_type, is_required=False)
        db.session.add(question)
        db.session.flush()
        db.session.add(FormQuestionTranslation(question.id, 'en', 'Extra', options=options))
        db.session.commit()
        return question.id

    def test_whitespace_around_an_answer_is_not_a_change(self):
        self.seed_static_data()
        response_id = self._start()
        self._submit(response_id)

        self._save(response_id, self.title_id, '  First title \n')
        self.assertEqual(self._submit(response_id)['version'], 1)

        self._save(response_id, self.title_id, 'First  title')
        self.assertEqual(self._submit(response_id)['version'], 2)

    def test_reordered_choices_are_not_a_change(self):
        self.seed_static_data()
        topics_id = self._add_question('checkboxes', options=[
            {'value': 'nlp', 'label': 'NLP'}, {'value': 'vision', 'label': 'Vision'},
            {'value': 'health', 'label': 'Health'}])
        response_id = self._start()
        self._save(response_id, topics_id, 'nlp ; vision')
        self._submit(response_id)

        self._save(response_id, topics_id, 'vision ; nlp')
        self.assertEqual(self._submit(response_id)['version'], 1)

        self._save(response_id, topics_id, 'vision ; health')
        self.assertEqual(self._submit(response_id)['version'], 2)

    def test_reordered_words_in_a_text_answer_are_a_change(self):
        self.seed_static_data()
        response_id = self._start()
        self._save(response_id, self.notes_id, 'nlp ; vision')
        self._submit(response_id)

        self._save(response_id, self.notes_id, 'vision ; nlp')
        self.assertEqual(self._submit(response_id)['version'], 2)

    def test_a_file_uploaded_again_is_a_change(self):
        self.seed_static_data()
        file_id = self._add_question('file')
        response_id = self._start()
        self._save(response_id, file_id, json.dumps({'filename': 'blob-1', 'rename': 'paper.pdf'}))
        self._submit(response_id)

        # The same file sent again is stored under a new id.
        self._save(response_id, file_id, json.dumps({'filename': 'blob-2', 'rename': 'paper.pdf'}))
        self.assertEqual(self._submit(response_id)['version'], 2)

    def test_blank_answer_is_not_a_change(self):
        self.seed_static_data()
        response_id = self._start()
        self._submit(response_id)

        self._save(response_id, self.notes_id, '   ')
        data = self._submit(response_id)

        self.assertEqual(data['version'], 1)
        self.assertEqual(len(self._versions(response_id)), 1)

    def test_resubmit_after_withdrawal_keeps_the_version_when_unchanged(self):
        self.seed_static_data()
        response_id = self._start()
        self._submit(response_id)
        status, _ = self._json(
            'post', '/api/v1/forms/{}/responses/{}/withdraw'.format(self.form_id, response_id),
            self.author_headers)
        self.assertEqual(status, 200)

        data = self._submit(response_id)

        self.assertEqual(data['version'], 1)
        self.assertEqual(len(self._versions(response_id)), 1)

    def test_admin_submit_stores_a_version(self):
        self.seed_static_data()
        response_id = self._start()

        status, data = self._json(
            'patch',
            '/api/v1/forms/{}/responses/{}/admin-status?event_id={}'.format(
                self.form_id, response_id, self.event_id),
            self.admin_headers, {'is_submitted': True})

        self.assertEqual(status, 200, data)
        self.assertEqual(data['version'], 1)
        self.assertEqual(len(self._versions(response_id)), 1)

    def test_deleting_a_response_deletes_its_versions(self):
        self.seed_static_data()
        response_id = self._start()
        self._submit(response_id)

        db.session.delete(db.session.query(FormResponse).get(response_id))
        db.session.commit()

        self.assertEqual(self._versions(response_id), [])
