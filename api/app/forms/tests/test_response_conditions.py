"""Visibility conditions on the response being filled in: whether it has been
submitted before, and what its latest decision is."""
from datetime import timedelta

from app import db
from app.forms.models import FormQuestion, FormQuestionTranslation, FormResponse, FormSection
from app.forms.response_state import ResponseState, expression_error, uses_response_state
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase
from app.forms.visibility import VisibilityEvaluator

SUBMITTED_BEFORE = {'submitted_before': True}
ONCE_ACCEPTED = {'decision_in': ['ACCEPTED']}


class State:
    """Stands in for a ResponseState."""

    def __init__(self, submitted_before, decision_status=None):
        self.submitted_before = submitted_before
        self.decision_status = decision_status


class ResponseConditionEvaluationTest(PaperDecisionTestCase):

    def evaluate(self, expression, state):
        return VisibilityEvaluator.evaluate(expression, set(), state)

    def test_submitted_before(self):
        self.assertFalse(self.evaluate(SUBMITTED_BEFORE, State(False)))
        self.assertTrue(self.evaluate(SUBMITTED_BEFORE, State(True)))
        self.assertTrue(self.evaluate({'submitted_before': False}, State(False)))
        self.assertFalse(self.evaluate({'submitted_before': False}, State(True)))

    def test_decision_in(self):
        self.assertFalse(self.evaluate(ONCE_ACCEPTED, State(True)))
        self.assertFalse(self.evaluate(ONCE_ACCEPTED, State(True, 'REJECTED')))
        self.assertTrue(self.evaluate(ONCE_ACCEPTED, State(True, 'ACCEPTED')))
        self.assertTrue(self.evaluate({'decision_in': ['REJECTED', 'ACCEPTED']}, State(True, 'ACCEPTED')))

    def test_they_combine_with_the_rest_of_the_language(self):
        either = {'operator': 'OR', 'conditions': [ONCE_ACCEPTED, {'tag': 'invited_guest'}]}
        self.assertTrue(VisibilityEvaluator.evaluate(either, {'invited_guest'}, State(True)))
        self.assertFalse(VisibilityEvaluator.evaluate(either, set(), State(True)))
        not_yet = {'operator': 'NOT', 'conditions': [SUBMITTED_BEFORE]}
        self.assertTrue(self.evaluate(not_yet, State(False)))

    def test_they_match_nothing_without_a_response(self):
        for expression in (SUBMITTED_BEFORE, {'submitted_before': False}, ONCE_ACCEPTED):
            self.assertFalse(VisibilityEvaluator.evaluate(expression, set()), expression)

    def test_a_decision_condition_with_no_decisions_restricts_nothing(self):
        self.assertTrue(self.evaluate({'decision_in': []}, State(False)))

    def test_other_conditions_match_nothing_in_a_response_state(self):
        self.seed_static_data()
        state = ResponseState(db.session.query(FormResponse).get(self.paper_id))
        for expression in ({'tag_id': 1}, {'attended': True}, {'form_submitted': 1},
                           {'key': 'title', 'operator': 'IS_NOT_EMPTY'}):
            self.assertFalse(VisibilityEvaluator.evaluate(expression, set(), state), expression)

    def test_response_state_reads_the_response(self):
        self.seed_static_data()
        state = ResponseState(db.session.query(FormResponse).get(self.paper_id))
        self.assertTrue(state.submitted_before)
        self.assertIsNone(state.decision_status)
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        state = ResponseState(db.session.query(FormResponse).get(self.paper_id))
        self.assertEqual(state.decision_status, 'ACCEPT_W_REVISION')

    def test_uses_response_state(self):
        self.assertFalse(uses_response_state(None))
        self.assertFalse(uses_response_state({'tag': 'invited_guest'}))
        self.assertTrue(uses_response_state(SUBMITTED_BEFORE))
        self.assertTrue(uses_response_state(
            {'operator': 'AND', 'conditions': [{'tag': 'x'}, {'operator': 'NOT', 'conditions': [ONCE_ACCEPTED]}]}))

    def test_expression_validation(self):
        self.assertIsNone(expression_error(None))
        self.assertIsNone(expression_error({'tag': 'invited_guest'}))
        self.assertIsNone(expression_error(SUBMITTED_BEFORE))
        self.assertIsNone(expression_error({'decision_in': []}))
        self.assertIsNone(expression_error({'operator': 'AND', 'conditions': [SUBMITTED_BEFORE, ONCE_ACCEPTED]}))
        self.assertIsNotNone(expression_error({'submitted_before': 'yes'}))
        self.assertIsNotNone(expression_error({'decision_in': 'ACCEPTED'}))
        self.assertIsNotNone(expression_error({'decision_in': ['REVIEW']}))
        self.assertIsNotNone(expression_error({'operator': 'OR', 'conditions': [{'decision_in': ['MAYBE']}]}))


class ConditionalQuestionTestCase(PaperDecisionTestCase):
    """The paper form with a second, required question shown on EXPRESSION."""

    EXPRESSION = None

    def seed_static_data(self):
        super().seed_static_data()
        title = db.session.query(FormQuestion).get(self.title_id)
        extra = FormQuestion(form_id=self.paper_form_id, section_id=title.section_id, order=2,
                             question_type='long-text', is_required=True,
                             tag_expression=self.EXPRESSION)
        db.session.add(extra)
        db.session.flush()
        db.session.add(FormQuestionTranslation(extra.id, 'en', 'Asked later'))
        db.session.commit()
        self.extra_id = extra.id

    def _save(self, answers):
        return self._json(
            'put', '/api/v1/forms/{}/responses'.format(self.paper_form_id), self.author_headers,
            {'response_id': self.paper_id,
             'answers': [{'question_id': question_id, 'value': value} for question_id, value in answers.items()]})

    def _submit(self):
        return self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.paper_form_id, self.paper_id),
            self.author_headers)

    def _decide_later(self, status):
        paper = db.session.query(FormResponse).get(self.paper_id)
        paper.submitted_timestamp -= timedelta(minutes=1)
        db.session.commit()
        self._decide(status, self.paper_id)

    def _structure(self):
        status, data = self._json(
            'get', '/api/v1/forms/{}/structure?include_inactive=true'.format(self.paper_form_id),
            self.admin_headers)
        self.assertEqual(status, 200, data)
        return data

    def _save_structure(self, data):
        return self._json('put', '/api/v1/forms/{}/structure'.format(self.paper_form_id),
                          self.admin_headers, data)


class SubmittedBeforeQuestionTest(ConditionalQuestionTestCase):

    EXPRESSION = SUBMITTED_BEFORE

    def test_the_first_submission_does_not_need_it(self):
        self.seed_static_data()
        # _submit_paper creates a new paper and submits it once, without the answer.
        another = self._submit_paper('Another paper')
        self.assertEqual(db.session.query(FormResponse).get(another).version, 1)

    def test_a_resubmission_needs_it(self):
        self.seed_static_data()
        self._edit_paper('Second title')
        status, data = self._submit()
        self.assertEqual(status, 400)
        self.assertIn(self.extra_id, [d['question_id'] for d in data['details']])

        status, data = self._save({self.extra_id: 'Dear reviewers'})
        self.assertEqual(status, 200, data)
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertEqual(data['version'], 2)

    def test_resubmitting_after_a_withdrawal_needs_it(self):
        self.seed_static_data()
        status, data = self._json(
            'post', '/api/v1/forms/{}/responses/{}/withdraw'.format(self.paper_form_id, self.paper_id),
            self.author_headers)
        self.assertEqual(status, 200, data)
        status, data = self._submit()
        self.assertEqual(status, 400)
        self.assertIn(self.extra_id, [d['question_id'] for d in data['details']])

    def test_saving_an_edit_does_not_need_it_yet(self):
        self.seed_static_data()
        status, data = self._save({self.title_id: ''})
        self.assertEqual(status, 400)
        # The edit is refused for the title it blanks, not for the later question.
        self.assertEqual({d['question_id'] for d in data['details']}, {self.title_id})

        status, data = self._save({self.title_id: 'Second title'})
        self.assertEqual(status, 200, data)

    def test_submitting_again_unchanged_does_not_ask_for_it(self):
        self.seed_static_data()
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertTrue(data['unchanged'])
        self.assertEqual(data['version'], 1)

    def test_the_condition_round_trips_through_the_form_editor(self):
        self.seed_static_data()
        data = self._structure()
        self.assertEqual(data['sections'][0]['questions'][1]['tag_expression'], SUBMITTED_BEFORE)
        data['sections'][0]['questions'][1]['tag_expression'] = ONCE_ACCEPTED
        status, result = self._save_structure(data)
        self.assertEqual(status, 200, result)
        self.assertEqual(db.session.query(FormQuestion).get(self.extra_id).tag_expression, ONCE_ACCEPTED)

    def test_structure_update_rejects_a_malformed_condition(self):
        self.seed_static_data()
        for expression in ({'submitted_before': 'yes'}, {'decision_in': ['NOT_A_DECISION']}):
            data = self._structure()
            data['sections'][0]['questions'][1]['tag_expression'] = expression
            status, result = self._save_structure(data)
            self.assertEqual(status, 400, expression)
        data = self._structure()
        data['sections'][0]['tag_expression'] = {'decision_in': 'ACCEPTED'}
        status, result = self._save_structure(data)
        self.assertEqual(status, 400, result)


class DecisionQuestionTest(ConditionalQuestionTestCase):

    EXPRESSION = ONCE_ACCEPTED

    def test_not_needed_before_the_decision(self):
        self.seed_static_data()
        self._edit_paper('Second title')
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertIsNone(data['decision_status'])

    def test_not_needed_after_another_decision(self):
        self.seed_static_data()
        self._decide_later('ACCEPT_W_REVISION')
        self._edit_paper('Revised title')
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertEqual(data['decision_status'], 'ACCEPT_W_REVISION')

    def test_needed_once_the_decision_is_listed(self):
        self.seed_static_data()
        self._decide_later('ACCEPTED')
        self._edit_paper('Final title')
        status, data = self._submit()
        self.assertEqual(status, 400)
        self.assertIn(self.extra_id, [d['question_id'] for d in data['details']])

        status, data = self._save({self.extra_id: 'sources.zip'})
        self.assertEqual(status, 200, data)
        status, data = self._submit()
        self.assertEqual(status, 200, data)
        self.assertEqual(data['decision_status'], 'ACCEPTED')

    def test_an_answer_given_while_hidden_is_not_validated(self):
        self.seed_static_data()
        question = db.session.query(FormQuestion).get(self.extra_id)
        question.type = 'numeric'
        db.session.commit()
        status, data = self._save({self.title_id: 'Second title', self.extra_id: 'not a number'})
        self.assertEqual(status, 200, data)
        status, data = self._submit()
        self.assertEqual(status, 200, data)


class ConditionalSectionTest(ConditionalQuestionTestCase):
    """A whole section shown once the paper is accepted."""

    def seed_static_data(self):
        super().seed_static_data()
        section = FormSection(form_id=self.paper_form_id, order=2, tag_expression=ONCE_ACCEPTED)
        db.session.add(section)
        db.session.flush()
        question = db.session.query(FormQuestion).get(self.extra_id)
        question.section_id = section.id
        db.session.commit()

    def test_its_questions_wait_for_the_decision(self):
        self.seed_static_data()
        self._edit_paper('Second title')
        status, data = self._submit()
        self.assertEqual(status, 200, data)

        self._decide_later('ACCEPTED')
        # Saving an edit doesn't need the section's questions yet; sending
        # the next version does.
        status, data = self._save({self.title_id: 'Final title'})
        self.assertEqual(status, 200, data)
        status, data = self._submit()
        self.assertEqual(status, 400)
        self.assertIn(self.extra_id, [d['question_id'] for d in data['details']])
