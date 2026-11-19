"""The lock_until_revision form setting: the decisions that reopen a submitted
paper for its author. Empty or missing means no lock. With the lock on, the
author can't edit or resubmit a submitted or withdrawn response unless the
newest decision on it was made after its latest submission, is on its current
version and is one of the listed decisions. Submitting again, changed or not,
locks it until the next decision. A draft is never locked."""
from app.forms.decision_options import DECISIONS
from app.outcome.repository import OutcomeRepository

SETTING = 'lock_until_revision'

LOCKED = ({'message': 'This submission is locked while it is under review.'}, 403)


def validate_lock_until_revision(settings):
    """An error message if lock_until_revision in `settings` is malformed, else None."""
    if not isinstance(settings, dict):
        return None
    decisions = settings.get(SETTING)
    if decisions is None:
        return None
    if not isinstance(decisions, list) or not all(isinstance(d, str) and d in DECISIONS for d in decisions):
        return 'settings.{} must be a list of decisions, from: {}'.format(SETTING, ', '.join(DECISIONS))
    return None


def is_locked(response):
    """Whether `response`'s author may not change or resubmit it now."""
    reopening = (response.form.settings or {}).get(SETTING) or []
    if not reopening:
        return False
    if not (response.is_submitted or response.is_withdrawn):
        return False
    decision = OutcomeRepository.get_latest_for_response(response.id)
    return not (decision is not None
                and decision.form_response_version == response.version
                and (response.submitted_timestamp is None
                     or decision.timestamp >= response.submitted_timestamp)
                and decision.status.name in reopening)
