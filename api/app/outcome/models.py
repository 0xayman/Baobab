from datetime import datetime
from app import db
from enum import Enum

from sqlalchemy.types import String, TypeDecorator

class Status(Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WAITLIST = "waitlist"
    REVIEW = "in review"
    ACCEPT_W_REVISION = "accept with minor revision"
    REJECT_W_ENCOURAGEMENT = "reject with encouragement to resubmit"

class UnknownStatus(object):
    """A stored decision this code has no Status member for, such as one
    recorded by newer code before a rollback. It reads like a Status (name,
    value) so screens show it instead of failing, and equals no Status."""

    def __init__(self, name):
        self.name = name
        self.value = name

    def __eq__(self, other):
        return isinstance(other, UnknownStatus) and other.name == self.name

    def __hash__(self):
        return hash(('UnknownStatus', self.name))

    def __repr__(self):
        return 'UnknownStatus({!r})'.format(self.name)


class StatusType(TypeDecorator):
    """The status name in a text column. Writing checks it against Status;
    reading gives an UnknownStatus for a name Status doesn't have."""
    impl = String(50)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None or isinstance(value, (Status, UnknownStatus)):
            return None if value is None else value.name
        return Status[value].name

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        try:
            return Status[value]
        except KeyError:
            return UnknownStatus(value)


class Outcome(db.Model):
    id = db.Column(db.Integer(), primary_key = True, nullable = False)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable = False)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable = False)
    # Stored as the status name in a text column and checked in Python, so a
    # new decision needs a new Status member but no database migration.
    status = db.Column(StatusType(), nullable = False)
    timestamp = db.Column(db.DateTime(), nullable = False)
    latest = db.Column(db.Boolean(), nullable = False)
    updated_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    # The paper (application FormResponse) and its version the decision is
    # on. Null for a decision on the person rather than a paper.
    form_response_id = db.Column(db.Integer(), db.ForeignKey('form_response.id', ondelete='SET NULL'),
                                 nullable=True)
    __table_args__ = (db.Index('idx_outcome_form_response_id', 'form_response_id'),)
    form_response_version = db.Column(db.Integer(), nullable=True)

    event = db.relationship('Event', foreign_keys=[event_id])
    user = db.relationship('AppUser', foreign_keys=[user_id])
    updated_by_user = db.relationship('AppUser', foreign_keys=[updated_by_user_id])
    form_response = db.relationship('FormResponse', foreign_keys=[form_response_id])

    def __init__(self,
                 event_id,
                 user_id,
                 status,
                 updated_by_user_id
                 ):
        self.event_id = event_id
        self.user_id = user_id
        self.status = status
        self.timestamp = datetime.now()
        self.latest = True
        self.updated_by_user_id = updated_by_user_id

    def link_response(self, response):
        """Put this decision on `response`, at its current version."""
        self.form_response_id = response.id
        self.form_response_version = response.version

    def reset_latest(self):
        self.latest = False