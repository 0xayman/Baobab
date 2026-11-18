"""The decision_options form setting: the decisions an application form offers
editors, as outcome status names. Missing or empty means the event type's
usual decisions apply."""
from app.outcome.models import Status

SETTING = 'decision_options'

# REVIEW ("in review") is the state before a decision, not a decision.
DECISIONS = [name for name in Status.__members__ if name != Status.REVIEW.name]


def validate_decision_options(settings):
    """An error message if decision_options in `settings` is malformed, else None."""
    if not isinstance(settings, dict):
        return None
    options = settings.get(SETTING)
    if options is None:
        return None
    if not isinstance(options, list) or not all(isinstance(o, str) and o in DECISIONS for o in options):
        return 'settings.{} must be a list of decisions, from: {}'.format(SETTING, ', '.join(DECISIONS))
    return None


def decision_options(form):
    """The form's decision options, or None when it doesn't set any."""
    return list((form.settings or {}).get(SETTING) or []) or None
