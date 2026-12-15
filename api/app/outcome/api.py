import traceback
from flask_restful import reqparse, fields, marshal_with, inputs
import flask_restful as restful
from flask import g, request
from sqlalchemy.exc import SQLAlchemyError

from app.forms import own_papers
from app.forms import system as form_system
from app.forms.decision_options import decision_option
from app.forms.models import FormResponse
from app.outcome.models import Outcome, Status
from app.outcome.repository import OutcomeRepository as outcome_repository
from app.events.repository import EventRepository as event_repository
from app.users.repository import UserRepository as user_repository
from app.email_template.service import queue_email

from app.utils.auth import auth_required, event_admin_required, review_manager_required
from app import LOGGER
from app import db
from app.utils import errors


def _extract_status(outcome):
    if not isinstance(outcome, Outcome):
        return None
    return outcome.status.name

outcome_fields = {
    'id': fields.Integer,
    'status': fields.String(attribute=_extract_status),
    'timestamp': fields.DateTime(dt_format='iso8601'),
    'form_response_id': fields.Integer,
    'form_response_version': fields.Integer,
}


# The email each decision sends its person. Accepted candidates of an event
# hear through their offer, so ACCEPTED is only emailed when asked for.
DECISION_EMAILS = {
    Status.REJECTED: 'outcome-rejected',
    Status.WAITLIST: 'outcome-waitlist',
    Status.ACCEPTED: 'outcome-accepted',
    Status.ACCEPT_W_REVISION: 'outcome-accept-w-revision',
    Status.REJECT_W_ENCOURAGEMENT: 'outcome-reject-w-encouragement',
}
# Events on the legacy form system have no decision options; for them these
# decisions are emailed by default.
LEGACY_EMAILED_BY_DEFAULT = (Status.REJECTED, Status.WAITLIST)


def _notify_by_default(event, status, option):
    """Whether a decision is emailed when the caller doesn't say. A decision on
    a paper follows its option; a decision on a person follows the matching
    option of the event's application form, and isn't emailed when that form
    doesn't offer it."""
    if option is not None:
        return option['notify']
    form = form_system.get_application_form(event)
    if form is not None:
        person_option = decision_option(form, status.name)
        return bool(person_option and person_option['notify'])
    if form_system.event_uses_new_forms(event):
        return False
    return status in LEGACY_EMAILED_BY_DEFAULT


# These templates can name the paper the decision is on.
PAPER_EMAILS = ('outcome-accepted', 'outcome-accept-w-revision', 'outcome-reject-w-encouragement')


def _response_for_outcome(response_id, user_id, event_id, to_decide=False):
    """The paper `response_id`, if it is `user_id`'s response to an application
    form of `event_id`; else None. A decision can only be recorded
    (`to_decide`) on a submitted, not withdrawn paper."""
    response = db.session.query(FormResponse).get(response_id)
    if (response is None or response.user_id != user_id
            or response.form.event_id != event_id
            or response.form.form_type != form_system.APPLICATION):
        return None
    if to_decide and (not response.is_submitted or response.is_withdrawn):
        return None
    return response


user_fields = {
    'id': fields.Integer,
    'email': fields.String,
    'firstname': fields.String,
    'lastname': fields.String,
    'user_title': fields.String
}

outcome_list_fields = {
    'id': fields.Integer,
    'status': fields.String(attribute=_extract_status),
    'timestamp': fields.DateTime(dt_format='iso8601'),
    'user': fields.Nested(user_fields),
    'updated_by_user': fields.Nested(user_fields)
}


class OutcomeAPI(restful.Resource):
    @review_manager_required
    @marshal_with(outcome_fields)
    def get(self, event_id):
        req_parser = reqparse.RequestParser()
        req_parser.add_argument('user_id', type=int, required=True)
        req_parser.add_argument('response_id', type=int, required=False)
        args = req_parser.parse_args()

        user_id = args['user_id']

        try:
            if args['response_id'] is not None:
                if _response_for_outcome(args['response_id'], user_id, event_id) is None:
                    return errors.OUTCOME_RESPONSE_NOT_VALID
                outcome = outcome_repository.get_latest_for_response(args['response_id'])
            else:
                outcome = outcome_repository.get_latest_by_user_for_event(user_id, event_id)
            if not outcome:
                return errors.OUTCOME_NOT_FOUND
            
            return outcome

        except SQLAlchemyError as e:
            LOGGER.error("Database error encountered: {}".format(e))            
            return errors.DB_NOT_AVAILABLE
        except: 
            LOGGER.error("Encountered unknown error: {}".format(traceback.format_exc()))
            return errors.DB_NOT_AVAILABLE

    @review_manager_required
    @marshal_with(outcome_fields)
    def post(self, event_id):
        req_parser = reqparse.RequestParser()
        req_parser.add_argument('user_id', type=int, required=True)
        req_parser.add_argument('outcome', type=str, required=True)
        req_parser.add_argument('response_id', type=int, required=False)
        # Whether to email the person; unset, the paper's form decides. A
        # paper that already had this decision is not emailed again.
        req_parser.add_argument('notify', type=inputs.boolean, required=False)
        args = req_parser.parse_args()

        event = event_repository.get_by_id(event_id)
        if not event:
            return errors.EVENT_NOT_FOUND

        user = user_repository.get_by_id(args['user_id'])
        if not user:
            return errors.USER_NOT_FOUND

        if args['user_id'] == own_papers.restricted_owner_id(event_id):
            return own_papers.OWN_PAPER

        try:
            status = Status[args['outcome']]
        except KeyError:
            return errors.OUTCOME_STATUS_NOT_VALID
        # "In review" is the state before a decision, so it is never recorded.
        if status == Status.REVIEW:
            return errors.OUTCOME_STATUS_NOT_VALID

        response = None
        option = None
        if args['response_id'] is not None:
            response = _response_for_outcome(args['response_id'], args['user_id'], event_id, to_decide=True)
            if response is None:
                return errors.OUTCOME_RESPONSE_NOT_VALID
            option = decision_option(response.form, status.name)
            if option is None:
                return errors.OUTCOME_NOT_OFFERED

        try:
            previous = (outcome_repository.get_latest_for_response(response.id)
                        if response is not None else None)
            # Re-recording a paper's current decision sends no second email.
            unchanged = previous is not None and previous.status == status

            # Set existing outcomes to no longer be the latest outcome
            existing_outcomes = outcome_repository.get_all_by_user_for_event(args['user_id'], event_id)
            for existing_outcome in existing_outcomes:
                existing_outcome.reset_latest()

            # Add new outcome
            outcome = Outcome(
                    event_id,
                    args['user_id'],
                    status,
                    g.current_user['id'])
            if response is not None:
                outcome.link_response(response)

            outcome_repository.add(outcome)
            db.session.commit()

            notify = args['notify']
            if notify is None:
                notify = _notify_by_default(event, status, option)
            email_type = DECISION_EMAILS.get(status)
            if notify and email_type and not unchanged:
                context = {'paper': response} if email_type in PAPER_EMAILS else None
                try:
                    queue_email(email_type, user, event=event, context=context)
                    db.session.commit()
                except Exception as e:
                    # The decision is saved; a failed email doesn't undo it.
                    db.session.rollback()
                    LOGGER.error('Could not queue {} email for user {}: {}'.format(email_type, user.id, e))

            return outcome, 201

        except SQLAlchemyError as e:
            LOGGER.error("Database error encountered: {}".format(e))            
            return errors.DB_NOT_AVAILABLE
        except: 
            LOGGER.error("Encountered unknown error: {}".format(traceback.format_exc()))
            return errors.DB_NOT_AVAILABLE


class OutcomeListAPI(restful.Resource):
    @event_admin_required
    @marshal_with(outcome_list_fields)
    def get(self, event_id):
        event = event_repository.get_by_id(event_id)
        if not event:
            return errors.EVENT_NOT_FOUND

        try:
            outcomes = outcome_repository.get_latest_for_event(event_id)
            return outcomes
        except SQLAlchemyError as e:
            LOGGER.error("Database error encountered: {}".format(e))            
            return errors.DB_NOT_AVAILABLE
        except: 
            LOGGER.error("Encountered unknown error: {}".format(traceback.format_exc()))
            return errors.DB_NOT_AVAILABLE



        
