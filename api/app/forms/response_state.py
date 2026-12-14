"""What a visibility expression can ask about the response being filled in:
whether it has been submitted before, and what its latest decision is.

    {"submitted_before": true}
    {"decision_in": ["ACCEPT_W_REVISION", "REJECT_W_ENCOURAGEMENT"]}

A section or question with such a condition is hidden, and so not required,
until the condition holds - a letter to reviewers that is only asked for on a
resubmission, or final files that are only asked for once a paper is accepted.
"""
from app.forms.decision_options import DECISIONS
from app.outcome.repository import OutcomeRepository

SUBMITTED_BEFORE = 'submitted_before'
DECISION_IN = 'decision_in'

_UNSET = object()


def latest_decision_status(response):
    """The status name of the response's latest decision, or None."""
    decision = OutcomeRepository.get_latest_for_response(response.id) if response.id else None
    return decision.status.name if decision is not None else None


class ResponseState:
    """The `context` VisibilityEvaluator reads the response conditions from.

    The conditions that need an eligibility context (tag ids, attendance,
    other forms, answer comparisons) match nothing here, as they do when a
    form is evaluated without a context.
    """
    tag_ids = frozenset()
    attended = None
    submitted_form_ids = frozenset()

    def __init__(self, response, decision_status=_UNSET):
        self._response = response
        self._decision_status = decision_status
        self.submitted_before = bool(response.version)

    @property
    def decision_status(self):
        # Looked up on first use: most forms have no decision condition.
        if self._decision_status is _UNSET:
            self._decision_status = latest_decision_status(self._response)
        return self._decision_status


def uses_response_state(expression):
    """Whether `expression` has a response condition anywhere in it."""
    if not isinstance(expression, dict):
        return False
    if SUBMITTED_BEFORE in expression or DECISION_IN in expression:
        return True
    return any(uses_response_state(condition) for condition in expression.get('conditions') or [])


def expression_error(expression):
    """An error message if a response condition in `expression` is malformed,
    else None."""
    if not isinstance(expression, dict):
        return None
    if SUBMITTED_BEFORE in expression and not isinstance(expression[SUBMITTED_BEFORE], bool):
        return '{} must be true or false'.format(SUBMITTED_BEFORE)
    if DECISION_IN in expression:
        decisions = expression[DECISION_IN]
        if not isinstance(decisions, list) or not all(isinstance(d, str) and d in DECISIONS for d in decisions):
            return '{} must be a list of decisions, from: {}'.format(DECISION_IN, ', '.join(DECISIONS))
    for condition in expression.get('conditions') or []:
        error = expression_error(condition)
        if error:
            return error
    return None
