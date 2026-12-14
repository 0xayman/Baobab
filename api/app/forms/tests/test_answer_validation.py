"""Tests for answer validation and the response lifecycle.

Covers the specific holes that let invalid responses through:
  - an unticked required checkbox stored as the string 'false' passed the
    required check on both client and server
  - configurable numeric bounds and word limits were never enforced anywhere
  - editing a submitted response silently un-submitted it
  - answers could be written against another form's questions
"""
import json

from app import db
from app.forms.models import (
    Form, FormSection, FormSectionTranslation,
    FormQuestion, FormQuestionTranslation, FormResponse, FormAnswer,
    ValidationError, answer_is_blank, count_words
)
from app.utils.testing import ApiTestCase


class AnswerValidationTest(ApiTestCase):

    def seed_static_data(self):
        event = self.add_event(key='VALIDATE2025')
        self.event_id = event.id
        admin = self.add_user('admin@example.com', 'Admin', 'User', password='pw')
        self.admin_id = admin.id
        self.add_event_role('admin', self.admin_id, self.event_id)
        applicant = self.add_user('applicant@example.com', 'App', 'Licant', password='pw')
        self.applicant_id = applicant.id
        self.headers = self.get_auth_header_for('applicant@example.com', 'pw')

    def _build_form(self, questions, is_open=True, allow_edits=True):
        """questions: list of dicts with type/is_required/settings/headline."""
        form = Form(
            event_id=self.event_id, created_by_user_id=self.admin_id,
            is_open=is_open, allow_edits=allow_edits
        )
        db.session.add(form)
        db.session.flush()

        section = FormSection(form_id=form.id, order=1)
        db.session.add(section)
        db.session.flush()
        db.session.add(FormSectionTranslation(
            form_section_id=section.id, language='en', name='Section'
        ))

        question_ids = []
        for index, spec in enumerate(questions, start=1):
            question = FormQuestion(
                form_id=form.id, section_id=section.id, order=index,
                question_type=spec['type'],
                is_required=spec.get('is_required', False),
                settings=spec.get('settings')
            )
            db.session.add(question)
            db.session.flush()
            db.session.add(FormQuestionTranslation(
                form_question_id=question.id, language='en',
                headline=spec.get('headline', f'Question {index}'),
                validation_regex=spec.get('validation_regex'),
                options=spec.get('options')
            ))
            question_ids.append(question.id)

        db.session.commit()
        return form.id, question_ids

    def _create_response(self, form_id, answers):
        return self.app.post(
            f'/api/v1/forms/{form_id}/response',
            data=json.dumps({'language': 'en', 'answers': answers}),
            headers=self.headers,
            content_type='application/json'
        )

    def _submit(self, form_id, response_id):
        return self.app.post(
            f'/api/v1/forms/{form_id}/responses/{response_id}/submit',
            data=json.dumps({}), headers=self.headers, content_type='application/json'
        )

    def _errors(self, response):
        return {e['question_id']: e['error'] for e in json.loads(response.data)['details']}

    # ------------------------------------------------------------------
    # Blank-answer semantics
    # ------------------------------------------------------------------

    def test_answer_is_blank_treats_unticked_checkbox_as_empty(self):
        self.assertTrue(answer_is_blank('single-checkbox', 'false'))
        self.assertTrue(answer_is_blank('single-checkbox', 'False'))
        self.assertTrue(answer_is_blank('single-checkbox', ''))
        self.assertFalse(answer_is_blank('single-checkbox', 'true'))
        # 'false' is a perfectly good text answer for any other type
        self.assertFalse(answer_is_blank('short-text', 'false'))

    def test_count_words(self):
        self.assertEqual(count_words(''), 0)
        self.assertEqual(count_words('Hello, my name is Bob.'), 5)
        self.assertEqual(count_words('  spaced   out  words '), 3)

    def test_required_checkbox_cannot_be_submitted_unticked(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'single-checkbox', 'is_required': True, 'headline': 'I agree'}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': 'false'}])
        self.assertEqual(created.status_code, 201)
        response_id = json.loads(created.data)['id']

        submitted = self._submit(form_id, response_id)
        self.assertEqual(submitted.status_code, 400)
        self.assertEqual(self._errors(submitted)[question_id], ValidationError.REQUIRED.value)
        self.assertFalse(db.session.query(FormResponse).get(response_id).is_submitted)

    def test_required_checkbox_accepted_when_ticked(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'single-checkbox', 'is_required': True, 'headline': 'I agree'}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': 'true'}])
        response_id = json.loads(created.data)['id']
        self.assertEqual(self._submit(form_id, response_id).status_code, 200)

    # ------------------------------------------------------------------
    # Numeric bounds
    # ------------------------------------------------------------------

    def test_numeric_bounds_enforced(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'numeric', 'settings': {'min_value': 0, 'max_value': 10}}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': '9999'}])
        response_id = json.loads(created.data)['id']

        submitted = self._submit(form_id, response_id)
        self.assertEqual(submitted.status_code, 400)
        self.assertEqual(
            self._errors(submitted)[question_id], ValidationError.ABOVE_MAX_VALUE.value
        )

    def test_numeric_below_minimum_rejected(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'numeric', 'settings': {'min_value': 5}}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': '1'}])
        response_id = json.loads(created.data)['id']
        submitted = self._submit(form_id, response_id)
        self.assertEqual(submitted.status_code, 400)
        self.assertEqual(
            self._errors(submitted)[question_id], ValidationError.BELOW_MIN_VALUE.value
        )

    def test_numeric_within_bounds_accepted(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'numeric', 'settings': {'min_value': 0, 'max_value': 10}}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': '7'}])
        response_id = json.loads(created.data)['id']
        self.assertEqual(self._submit(form_id, response_id).status_code, 200)

    def test_decimal_places_enforced(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'numeric', 'settings': {'min_value': 1, 'max_value': 5, 'decimal_places': 0}}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': '2.5'}])
        response_id = json.loads(created.data)['id']
        submitted = self._submit(form_id, response_id)
        self.assertEqual(submitted.status_code, 400)
        self.assertEqual(
            self._errors(submitted)[question_id], ValidationError.TOO_MANY_DECIMAL_PLACES.value
        )

    def test_trailing_zeros_do_not_count_as_decimal_places(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'numeric', 'settings': {'decimal_places': 0}}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': '3.0'}])
        response_id = json.loads(created.data)['id']
        self.assertEqual(self._submit(form_id, response_id).status_code, 200)

    def test_decimal_places_allow_up_to_the_setting(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'numeric', 'settings': {'decimal_places': 2}}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': '4.25'}])
        response_id = json.loads(created.data)['id']
        self.assertEqual(self._submit(form_id, response_id).status_code, 200)

    def test_nan_and_infinity_are_not_numbers(self):
        self.seed_static_data()
        for value in ('nan', 'inf'):
            form_id, [question_id] = self._build_form([
                {'type': 'numeric', 'settings': {'min_value': 1, 'max_value': 5}}
            ])
            created = self._create_response(form_id, [{'question_id': question_id, 'value': value}])
            response_id = json.loads(created.data)['id']
            submitted = self._submit(form_id, response_id)
            self.assertEqual(submitted.status_code, 400, value)
            self.assertEqual(self._errors(submitted)[question_id], ValidationError.NOT_A_NUMBER.value)

    def test_decimal_places_helper(self):
        from app.forms.models import has_at_most_decimal_places
        self.assertTrue(has_at_most_decimal_places('3', 0))
        self.assertTrue(has_at_most_decimal_places(' 3.00 ', 0))
        self.assertFalse(has_at_most_decimal_places('3.5', 0))
        self.assertTrue(has_at_most_decimal_places('3.5', 1))
        self.assertFalse(has_at_most_decimal_places('3.55', 1))
        self.assertFalse(has_at_most_decimal_places('abc', 2))
        # Beyond Decimal's 28-digit precision, which made quantize() raise.
        self.assertTrue(has_at_most_decimal_places('1e50', 0))
        self.assertTrue(has_at_most_decimal_places('123456789012345678901234567890', 0))
        self.assertFalse(has_at_most_decimal_places('nan', 2))

    def test_decimal_places_setting_is_read_defensively(self):
        from app.forms.models import decimal_places_setting
        self.assertEqual(decimal_places_setting({'decimal_places': 0}), 0)
        self.assertEqual(decimal_places_setting({'decimal_places': '2'}), 2)
        self.assertIsNone(decimal_places_setting({}))
        self.assertIsNone(decimal_places_setting({'decimal_places': ''}))
        self.assertIsNone(decimal_places_setting({'decimal_places': 'abc'}))
        self.assertIsNone(decimal_places_setting({'decimal_places': -1}))

    def test_underscores_are_not_numbers(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([{'type': 'numeric'}])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': '1_0'}])
        response_id = json.loads(created.data)['id']
        submitted = self._submit(form_id, response_id)
        self.assertEqual(submitted.status_code, 400)
        self.assertEqual(self._errors(submitted)[question_id], ValidationError.NOT_A_NUMBER.value)

    # ------------------------------------------------------------------
    # File rules
    # ------------------------------------------------------------------

    def _file(self, name):
        return json.dumps({'filename': 'abc123', 'rename': name})

    def test_accepted_file_types_are_checked_on_submit(self):
        self.seed_static_data()
        settings = {'accepted_extensions': ['.pdf', '.docx', '.zip']}
        for name, status in (('paper.PDF', 200), ('paper.docx', 200), ('sources.zip', 200), ('virus.exe', 400)):
            form_id, [question_id] = self._build_form([{'type': 'file', 'settings': settings}])
            created = self._create_response(form_id, [{'question_id': question_id, 'value': self._file(name)}])
            submitted = self._submit(form_id, json.loads(created.data)['id'])
            self.assertEqual(submitted.status_code, status, name)
            if status == 400:
                self.assertEqual(self._errors(submitted)[question_id],
                                 ValidationError.FILE_TYPE_NOT_ALLOWED.value)

    def test_extensions_saved_loosely_still_match(self):
        from app.forms.models import normalise_extensions, has_extension
        extensions = normalise_extensions([' PDF', '.Docx ', '', 'zip'])
        self.assertEqual(extensions, ['.pdf', '.docx', '.zip'])
        self.assertTrue(has_extension('Paper.PDF', extensions))
        self.assertFalse(has_extension('notpdf', extensions))
        self.assertFalse(has_extension('paper.xpdf', extensions))

    def test_any_file_type_without_the_setting(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([{'type': 'file'}])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': self._file('notes.txt')}])
        self.assertEqual(self._submit(form_id, json.loads(created.data)['id']).status_code, 200)

    def test_multi_file_count_and_types(self):
        self.seed_static_data()
        settings = {'accepted_extensions': ['.pdf'], 'max_files': 2}
        files = lambda *names: json.dumps([{'id': i, 'filename': 'f%d' % i, 'file': 'f%d' % i, 'rename': n}
                                          for i, n in enumerate(names)])
        cases = ((files('a.pdf', 'b.pdf'), None), (files('a.pdf', 'b.pdf', 'c.pdf'), ValidationError.TOO_MANY_FILES),
                 (files('a.pdf', 'b.zip'), ValidationError.FILE_TYPE_NOT_ALLOWED))
        for value, error in cases:
            form_id, [question_id] = self._build_form([{'type': 'multi-file', 'settings': settings}])
            created = self._create_response(form_id, [{'question_id': question_id, 'value': value}])
            submitted = self._submit(form_id, json.loads(created.data)['id'])
            if error is None:
                self.assertEqual(submitted.status_code, 200)
            else:
                self.assertEqual(self._errors(submitted)[question_id], error.value)

    def test_uploaded_file_names(self):
        from app.forms.models import uploaded_file_names
        self.assertEqual(uploaded_file_names(self._file('a.pdf')), ['a.pdf'])
        self.assertEqual(uploaded_file_names('[{"rename": "a.pdf"}, {"name": "My CV"}]'), ['a.pdf', None])
        self.assertEqual(uploaded_file_names('bare-blob-id'), [None])
        self.assertEqual(uploaded_file_names(''), [])

    # ------------------------------------------------------------------
    # Word limits (replacing the old generated word-limit regex)
    # ------------------------------------------------------------------

    def test_word_limits_enforced(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'long-text', 'settings': {'min_words': 3, 'max_words': 10}}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': 'Too short'}])
        response_id = json.loads(created.data)['id']
        submitted = self._submit(form_id, response_id)
        self.assertEqual(submitted.status_code, 400)
        self.assertEqual(
            self._errors(submitted)[question_id], ValidationError.TOO_FEW_WORDS.value
        )

    def test_prose_with_punctuation_and_accents_accepted(self):
        """The old regex-based word limit rejected any real prose."""
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'long-text', 'settings': {'min_words': 3, 'max_words': 10}}
        ])
        created = self._create_response(form_id, [
            {'question_id': question_id, 'value': "Bonjour, je m'appelle Amara — je suis née à Dakar."}
        ])
        response_id = json.loads(created.data)['id']
        self.assertEqual(self._submit(form_id, response_id).status_code, 200)

    def test_too_many_words_rejected(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'long-text', 'settings': {'max_words': 3}}
        ])
        created = self._create_response(form_id, [
            {'question_id': question_id, 'value': 'one two three four five'}
        ])
        response_id = json.loads(created.data)['id']
        submitted = self._submit(form_id, response_id)
        self.assertEqual(submitted.status_code, 400)
        self.assertEqual(
            self._errors(submitted)[question_id], ValidationError.TOO_MANY_WORDS.value
        )

    # ------------------------------------------------------------------
    # Regex semantics
    # ------------------------------------------------------------------

    def test_regex_must_match_the_whole_answer(self):
        """re.fullmatch, so an unanchored pattern isn't satisfied by a substring."""
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'short-text', 'validation_regex': '[0-9]{4}'}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': 'abc1234'}])
        response_id = json.loads(created.data)['id']
        submitted = self._submit(form_id, response_id)
        self.assertEqual(submitted.status_code, 400)
        self.assertEqual(
            self._errors(submitted)[question_id],
            ValidationError.VALIDATION_REGEX_FAILED.value
        )

    def test_regex_accepts_full_match(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([
            {'type': 'short-text', 'validation_regex': '[0-9]{4}'}
        ])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': '1234'}])
        response_id = json.loads(created.data)['id']
        self.assertEqual(self._submit(form_id, response_id).status_code, 200)

    # ------------------------------------------------------------------
    # Display-only questions
    # ------------------------------------------------------------------

    def test_display_only_question_never_blocks_submission(self):
        self.seed_static_data()
        form_id, question_ids = self._build_form([
            {'type': 'sub-heading', 'is_required': True, 'headline': 'A heading'},
            {'type': 'short-text', 'is_required': False},
        ])
        created = self._create_response(form_id, [])
        response_id = json.loads(created.data)['id']
        self.assertEqual(self._submit(form_id, response_id).status_code, 200)

    # ------------------------------------------------------------------
    # Response lifecycle
    # ------------------------------------------------------------------

    def test_editing_a_submitted_response_keeps_it_submitted(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([{'type': 'short-text'}])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': 'First'}])
        response_id = json.loads(created.data)['id']
        self.assertEqual(self._submit(form_id, response_id).status_code, 200)

        updated = self.app.put(
            f'/api/v1/forms/{form_id}/response',
            data=json.dumps({
                'response_id': response_id,
                'answers': [{'question_id': question_id, 'value': 'Edited'}]
            }),
            headers=self.headers, content_type='application/json'
        )
        self.assertEqual(updated.status_code, 200)

        stored = db.session.query(FormResponse).get(response_id)
        self.assertTrue(stored.is_submitted, 'editing must not silently un-submit')
        self.assertIsNotNone(stored.submitted_timestamp)

    def test_cannot_edit_submitted_response_when_edits_disallowed(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([{'type': 'short-text'}], allow_edits=False)
        created = self._create_response(form_id, [{'question_id': question_id, 'value': 'First'}])
        response_id = json.loads(created.data)['id']
        self.assertEqual(self._submit(form_id, response_id).status_code, 200)

        updated = self.app.put(
            f'/api/v1/forms/{form_id}/response',
            data=json.dumps({
                'response_id': response_id,
                'answers': [{'question_id': question_id, 'value': 'Edited'}]
            }),
            headers=self.headers, content_type='application/json'
        )
        self.assertEqual(updated.status_code, 400)

    def test_cannot_submit_to_a_closed_form(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([{'type': 'short-text'}])
        created = self._create_response(form_id, [{'question_id': question_id, 'value': 'x'}])
        response_id = json.loads(created.data)['id']

        db.session.query(Form).get(form_id).is_open = False
        db.session.commit()

        # APPLICATIONS_CLOSED is a 403
        self.assertEqual(self._submit(form_id, response_id).status_code, 403)
        self.assertFalse(db.session.query(FormResponse).get(response_id).is_submitted)

    def test_answers_must_belong_to_the_form(self):
        self.seed_static_data()
        form_id, _ = self._build_form([{'type': 'short-text'}])
        other_form_id, [foreign_question_id] = self._build_form([{'type': 'short-text'}])

        created = self._create_response(
            form_id, [{'question_id': foreign_question_id, 'value': 'smuggled'}]
        )
        self.assertEqual(created.status_code, 400)
        self.assertEqual(
            db.session.query(FormAnswer).filter_by(question_id=foreign_question_id).count(), 0
        )

    def test_update_rejects_answers_from_another_form(self):
        self.seed_static_data()
        form_id, [question_id] = self._build_form([{'type': 'short-text'}])
        _, [foreign_question_id] = self._build_form([{'type': 'short-text'}])

        created = self._create_response(form_id, [{'question_id': question_id, 'value': 'ok'}])
        response_id = json.loads(created.data)['id']

        updated = self.app.put(
            f'/api/v1/forms/{form_id}/response',
            data=json.dumps({
                'response_id': response_id,
                'answers': [{'question_id': foreign_question_id, 'value': 'smuggled'}]
            }),
            headers=self.headers, content_type='application/json'
        )
        self.assertEqual(updated.status_code, 400)

    # ------------------------------------------------------------------
    # Structure updates can now clear fields
    # ------------------------------------------------------------------

    def test_switching_away_from_a_choice_type_clears_its_options(self):
        """Stale options used to reject every free-text answer as invalid."""
        self.seed_static_data()
        admin_headers = self.get_auth_header_for('admin@example.com', 'pw')
        form_id, [question_id] = self._build_form([{
            'type': 'combobox',
            'options': [{'value': 'a', 'label': 'Alpha'}]
        }])

        payload = {
            'sections': [{
                'id': db.session.query(FormQuestion).get(question_id).section_id,
                'order': 1,
                'name': {'en': 'Section'},
                'questions': [{
                    'id': question_id,
                    'order': 1,
                    'type': 'short-text',
                    'is_required': False,
                    'headline': {'en': 'Now free text'},
                    'options': {'en': []}
                }]
            }]
        }
        updated = self.app.put(
            f'/api/v1/forms/{form_id}/structure',
            data=json.dumps(payload), headers=admin_headers,
            content_type='application/json'
        )
        self.assertEqual(updated.status_code, 200)

        translation = db.session.query(FormQuestionTranslation).filter_by(
            form_question_id=question_id, language='en'
        ).first()
        self.assertFalse(translation.options)

        # And a free-text answer now submits cleanly
        created = self._create_response(form_id, [{'question_id': question_id, 'value': 'anything'}])
        response_id = json.loads(created.data)['id']
        self.assertEqual(self._submit(form_id, response_id).status_code, 200)

    def test_section_and_question_keys_can_be_cleared(self):
        self.seed_static_data()
        admin_headers = self.get_auth_header_for('admin@example.com', 'pw')
        form_id, [question_id] = self._build_form([{'type': 'short-text'}])
        question = db.session.query(FormQuestion).get(question_id)
        section_id = question.section_id
        question.key = 'old_key'
        db.session.query(FormSection).get(section_id).key = 'old_section_key'
        db.session.commit()

        payload = {
            'sections': [{
                'id': section_id, 'order': 1, 'name': {'en': 'Section'}, 'key': None,
                'questions': [{
                    'id': question_id, 'order': 1, 'type': 'short-text',
                    'is_required': False, 'headline': {'en': 'Q'}, 'key': None
                }]
            }]
        }
        updated = self.app.put(
            f'/api/v1/forms/{form_id}/structure',
            data=json.dumps(payload), headers=admin_headers,
            content_type='application/json'
        )
        self.assertEqual(updated.status_code, 200)
        self.assertIsNone(db.session.query(FormSection).get(section_id).key)
        self.assertIsNone(db.session.query(FormQuestion).get(question_id).key)

    def test_tag_expression_round_trips(self):
        """Section and question tag rules were previously never persisted."""
        self.seed_static_data()
        admin_headers = self.get_auth_header_for('admin@example.com', 'pw')
        form_id, [question_id] = self._build_form([{'type': 'short-text'}])
        section_id = db.session.query(FormQuestion).get(question_id).section_id

        expression = {'operator': 'OR', 'conditions': [{'tag': 'invited_guest'}]}
        payload = {
            'sections': [{
                'id': section_id, 'order': 1, 'name': {'en': 'Section'},
                'tag_expression': expression,
                'questions': [{
                    'id': question_id, 'order': 1, 'type': 'short-text',
                    'is_required': False, 'headline': {'en': 'Q'},
                    'tag_expression': {'tag': 'selected_attendee'}
                }]
            }]
        }
        updated = self.app.put(
            f'/api/v1/forms/{form_id}/structure',
            data=json.dumps(payload), headers=admin_headers,
            content_type='application/json'
        )
        self.assertEqual(updated.status_code, 200)

        self.assertEqual(db.session.query(FormSection).get(section_id).tag_expression, expression)
        self.assertEqual(
            db.session.query(FormQuestion).get(question_id).tag_expression,
            {'tag': 'selected_attendee'}
        )

        # And the serialized structure hands them back to the editor
        fetched = self.app.get(
            f'/api/v1/forms/{form_id}/structure', headers=admin_headers
        )
        data = json.loads(fetched.data)
        self.assertEqual(data['sections'][0]['tag_expression'], expression)
        self.assertEqual(
            data['sections'][0]['questions'][0]['tag_expression'],
            {'tag': 'selected_attendee'}
        )


class UserLookupBlankTest(ApiTestCase):

    def test_empty_list_is_blank_only_for_user_lookup(self):
        self.assertTrue(answer_is_blank('user-lookup', '[]'))
        self.assertTrue(answer_is_blank('user-lookup', ' [] '))
        self.assertFalse(answer_is_blank('user-lookup', '[{"user_id": 1}]'))
        self.assertFalse(answer_is_blank('short-text', '[]'))

    def test_new_validation_error_codes(self):
        self.assertEqual(ValidationError.INVALID_USER.value, 'invalid_user')
        self.assertEqual(ValidationError.TOO_FEW_USERS.value, 'too_few_users')
        self.assertEqual(ValidationError.TOO_MANY_USERS.value, 'too_many_users')
