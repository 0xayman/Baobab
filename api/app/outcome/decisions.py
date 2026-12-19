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
  card uses it too, but for a person with several submitted papers only when
  it is linked to one of them, and the card then names that paper, so one
  paper's decision never reads as if it were about all of them. Without such
  a link the card shows no decision and sends the author to their list.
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
    """The decision the person's event card shows, and the paper it must name.

    Returns (outcome, paper): their latest outcome, with paper None while they
    have at most one submitted paper on `application_form`. With several, the
    outcome is shown only if it is linked to a paper, and that paper is
    returned so the card can name it; otherwise (None, None)."""
    outcome = OutcomeRepository.get_latest_by_user_for_event(user_id, event_id)
    if outcome is None or submitted_paper_count(application_form, user_id) <= 1:
        return outcome, None
    if outcome.form_response is None:
        return None, None
    return outcome, outcome.form_response
