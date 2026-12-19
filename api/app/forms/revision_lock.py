"""Locking a submitted paper until a decision reopens it.

A form whose decision options include one with reopens_for_author locks its
submitted responses: the author can't edit or resubmit a submitted or
withdrawn response unless the newest decision on it was made after its latest
submission, is on its current version and reopens it. Submitting again,
changed or not, locks it until the next decision. A draft is never locked, and
a form none of whose decisions reopens has no lock."""
from app.forms.decision_options import reopening_statuses
from app.outcome.repository import OutcomeRepository

LOCKED = ({'message': 'This submission is locked while it is under review.'}, 403)


def is_locked(response):
    """Whether `response`'s author may not change or resubmit it now."""
    reopening = reopening_statuses(response.form)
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
