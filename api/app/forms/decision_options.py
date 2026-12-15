"""The decision_options form setting: the decisions the editors of an
application form can record on a response, each with what recording it does.

    [{"status": "ACCEPT_W_REVISION", "notify": true, "final": false}, ...]

`status` is an outcome status name. `notify` says whether the applicant is
emailed unless the editor chooses otherwise. `final` says whether the decision
ends the response's review, so that it leaves the review queues and counts.

A form offers exactly the decisions it lists; a form without the setting
offers none.
"""
from app.outcome.models import Status

SETTING = 'decision_options'

# Every outcome status but REVIEW ("in review"), which is the state before a
# decision, not a decision. The order, from accepting to turning down, is the
# order the form editor lists them in.
DECISIONS = ['ACCEPTED', 'ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'REJECTED', 'WAITLIST']
assert set(DECISIONS) == set(Status.__members__) - {Status.REVIEW.name}

_FLAGS = ('notify', 'final')


def option(status, notify=False, final=False):
    return {'status': status, 'notify': notify, 'final': final}


def _option_error(entry):
    if not isinstance(entry, dict) or entry.get('status') not in DECISIONS:
        return 'each needs a status from: {}'.format(', '.join(DECISIONS))
    if set(entry) - {'status', *_FLAGS}:
        return 'each may only have status, {}'.format(' and '.join(_FLAGS))
    for flag in _FLAGS:
        if not isinstance(entry.get(flag, False), bool):
            return '{} must be true or false'.format(flag)
    return None


def validate_decision_options(settings):
    """An error message if decision_options in `settings` is malformed, else None."""
    if not isinstance(settings, dict):
        return None
    options = settings.get(SETTING)
    if options is None:
        return None
    if not isinstance(options, list):
        return 'settings.{} must be a list of decisions'.format(SETTING)
    for entry in options:
        error = _option_error(entry)
        if error:
            return 'settings.{}: {}'.format(SETTING, error)
    statuses = [entry['status'] for entry in options]
    if len(set(statuses)) != len(statuses):
        return 'settings.{} lists a decision more than once'.format(SETTING)
    return None


def decision_options(form):
    """The decisions `form` offers, in the order it lists them."""
    return [option(entry['status'], bool(entry.get('notify')), bool(entry.get('final')))
            for entry in (form.settings or {}).get(SETTING) or []]


def decision_option(form, status_name):
    """The form's option for `status_name`, or None when it doesn't offer it."""
    return next((entry for entry in decision_options(form) if entry['status'] == status_name), None)


def final_statuses(form):
    """The names of the decisions that end the review of `form`'s responses."""
    return {entry['status'] for entry in decision_options(form) if entry['final']}
