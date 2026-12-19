"""Which decision each screen shows, worked out from the same outcome rows.

An outcome is recorded on a person in an event and, on the new forms, linked
to the paper (application response) and version it decides. Two readings
follow from those rows:

- A paper's decision is the newest outcome linked to it. The paper page, the
  author's list of papers, the Form Responses list, the revision lock, the
  visibility conditions, the new-file rule, the shared review answers and the
  review queues use it.
- A person's decision is their latest outcome in the event. Offers and the
  legacy response page use it, because both are about the person. The event
  card uses it only while the person has at most one submitted paper, so it
  can't show one paper's decision as if it were about all of them; an author
  with several papers is sent to their list of papers instead.
"""
from app import db
from app.forms.models import FormResponse
from app.outcome.models import Outcome
from app.outcome.repository import OutcomeRepository


def paper_decision(response_id):
    """The newest outcome linked to the paper, or None."""
    return OutcomeRepository.get_latest_for_response(response_id)


def paper_decisions(response_ids):
    """{response id: its newest linked outcome} for the papers that have one,
    in one query."""
    if not response_ids:
        return {}
    newest = {}
    rows = (db.session.query(Outcome)
            .filter(Outcome.form_response_id.in_(list(response_ids)))
            .order_by(Outcome.timestamp.desc(), Outcome.id.desc()))
    for outcome in rows:
        newest.setdefault(outcome.form_response_id, outcome)
    return newest


def submitted_paper_count(application_form, user_id):
    """How many papers the person has submitted, and not withdrawn, on the form."""
    if application_form is None:
        return 0
    return (db.session.query(FormResponse)
            .filter_by(form_id=application_form.id, user_id=user_id,
                       is_submitted=True, is_withdrawn=False)
            .count())


def card_decision(event_id, user_id, application_form=None):
    """The decision the person's event card shows: their latest outcome,
    unless they have more than one submitted paper on `application_form`."""
    if submitted_paper_count(application_form, user_id) > 1:
        return None
    return OutcomeRepository.get_latest_by_user_for_event(user_id, event_id)
