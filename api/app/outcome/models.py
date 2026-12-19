from datetime import datetime
from app import db
from enum import Enum

class Status(Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WAITLIST = "waitlist"
    REVIEW = "in review"
    ACCEPT_W_REVISION = "accept with minor revision"
    REJECT_W_ENCOURAGEMENT = "reject with encouragement to resubmit"

class Outcome(db.Model):
    id = db.Column(db.Integer(), primary_key = True, nullable = False)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable = False)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable = False)
    # Stored as the status name in a text column and checked in Python, so a
    # new decision needs a new Status member but no database migration.
    status = db.Column(db.Enum(Status, name='outcome_status', native_enum=False,
                               create_constraint=False, length=50),
                       nullable = False)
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