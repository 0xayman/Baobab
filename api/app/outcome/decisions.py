"""Which decision each screen shows, worked out from the same outcome rows.
Screens read decisions through the functions here.

An outcome is recorded on a person in an event and, on the new forms, linked
to the paper (application response) and version it decides. Two readings
follow from those rows:

- A paper's decision is the newest outcome linked to it. The paper page, the
  author's list of papers, the Form Responses list, the revision lock, the
  visibility conditions, the new-file rule, the shared review answers and the
  review queues use it.
- A person's decision is their latest outcome in the event. Offers and the
  legacy response page use it, because both are about the person. The event
  card uses it too, and hides it only when it would be ambiguous:
  - a decision linked to a paper is shown, and the card names that paper
    whenever the person has another submitted paper, so one paper's decision
    never reads as if it were about another;
  - a decision not linked to a paper is about the person, and is shown unless
    one of their submitted papers has its own, different decision.
  This holds for every event type, so an award or call taking several
  nominations still shows a rejected applicant their decision.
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


def form_decisions(form_id):
    """{response id: its newest linked outcome} for every paper of the form
    that has one."""
    newest = {}
    rows = (db.session.query(Outcome)
            .join(FormResponse, FormResponse.id == Outcome.form_response_id)
            .filter(FormResponse.form_id == form_id)
            .order_by(Outcome.timestamp.desc(), Outcome.id.desc()))
    for outcome in rows:
        newest.setdefault(outcome.form_response_id, outcome)
    return newest


def decided_versions(paper):
    """The versions of `paper` that have a decision."""
    rows = (db.session.query(Outcome.form_response_version)
            .filter(Outcome.form_response_id == paper.id, Outcome.form_response_version != None)  # noqa: E711
            .distinct())
    return {version for (version,) in rows}


def submitted_paper_ids(application_form, user_id):
    """Ids of the papers the person has submitted, and not withdrawn, on the form."""
    if application_form is None:
        return []
    rows = (db.session.query(FormResponse.id)
            .filter_by(form_id=application_form.id, user_id=user_id,
                       is_submitted=True, is_withdrawn=False))
    return [row.id for row in rows]


def card_decision(event_id, user_id, application_form=None):
    """The decision the person's event card shows, and the paper it must name.

    Returns (outcome, paper). `paper` is set when the outcome is linked to a
    paper and the person has another submitted paper on `application_form`.
    The outcome is None when there is none, or when an outcome not linked to a
    paper differs from the own decision of one of their submitted papers."""
    outcome = OutcomeRepository.get_latest_by_user_for_event(user_id, event_id)
    if outcome is None or application_form is None:
        return outcome, None
    papers = submitted_paper_ids(application_form, user_id)
    linked = outcome.form_response
    if linked is not None:
        others = [paper_id for paper_id in papers if paper_id != linked.id]
        return outcome, (linked if others else None)
    if len(papers) > 1 and any(decision.status != outcome.status
                               for decision in paper_decisions(papers).values()):
        return None, None
    return outcome, None
