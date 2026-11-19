"""The after_decision question setting: a list of decisions (outcome status
names). The question is hidden, and so not required, until the response's
latest decision is one of them - for example final files asked for once a
paper is accepted. Missing or empty means the question isn't held back."""
from app.forms.decision_options import DECISIONS
from app.outcome.repository import OutcomeRepository

SETTING = 'after_decision'


def validate_question_settings(settings):
    """An error message if after_decision in a question's `settings` is
    malformed, else None."""
    if not isinstance(settings, dict) or settings.get(SETTING) is None:
        return None
    decisions = settings[SETTING]
    if not isinstance(decisions, list) or not all(isinstance(d, str) and d in DECISIONS for d in decisions):
        return 'settings.{} must be a list of decisions, from: {}'.format(SETTING, ', '.join(DECISIONS))
    return None


def decisions_for(question):
    settings = question.settings if isinstance(question.settings, dict) else {}
    return settings.get(SETTING) or []


def latest_decision_status(response):
    """The status name of the response's latest decision, or None."""
    decision = OutcomeRepository.get_latest_for_response(response.id) if response.id else None
    return decision.status.name if decision is not None else None


def hidden_until_decision(question, response):
    """Whether `question` is hidden from `response` because the response has
    no decision yet that the question waits for."""
    decisions = decisions_for(question)
    return bool(decisions) and latest_decision_status(response) not in decisions
