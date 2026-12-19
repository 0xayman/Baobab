"""Give every application form its decision options.

A form offers exactly the decisions in its decision_options setting. Forms
without the setting get the decisions their event type has offered so far,
emailing the applicant by default for the decisions that already send an
email (rejected and waitlisted), so no event starts sending new emails.
Accepted and rejected end a response's review.

A setting stored as a list of status names becomes a list of options.
The applicant was emailed by default for every decision on such a form.

Revision ID: c6e1f48a2d90
Revises: 9f4c2a7d1e63
Create Date: 2026-12-14 19:37:46.000000

"""

# revision identifiers, used by Alembic.
revision = 'c6e1f48a2d90'
down_revision = '9f4c2a7d1e63'

import json

from alembic import op
import sqlalchemy as sa

SETTING = 'decision_options'

BY_EVENT_TYPE = {
    'JOURNAL': ('ACCEPTED', 'ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'REJECTED'),
    'CALL': ('ACCEPTED', 'REJECTED'),
    'EVENT': ('REJECTED', 'WAITLIST'),
}
EMAILED = ('REJECTED', 'WAITLIST')
FINAL = ('ACCEPTED', 'REJECTED')


def _application_forms(bind):
    return bind.execute(sa.text(
        "SELECT form.id, form.settings, CAST(event.event_type AS VARCHAR) "
        "FROM form JOIN event ON event.id = form.event_id "
        "WHERE form.form_type = 'application'"
    )).fetchall()


def _save(bind, form_id, settings):
    bind.execute(sa.text("UPDATE form SET settings = CAST(:settings AS json) WHERE id = :id"),
                 {'settings': json.dumps(settings), 'id': form_id})


def upgraded(settings, event_type):
    """`settings` with decision options, or None when they already have them."""
    settings = dict(settings or {})
    stored = settings.get(SETTING)
    if stored and all(isinstance(entry, dict) for entry in stored):
        return None
    if stored:
        options = [{'status': status, 'notify': True, 'final': status in FINAL} for status in stored]
    else:
        options = _defaults(event_type)
    settings[SETTING] = options
    return settings


def downgraded(settings, event_type):
    """`settings` with the options back as status names, or None when there
    are none. The setting is removed only when upgrade would give the same
    options back from no setting, so a form that emailed every decision keeps
    doing so after a downgrade and upgrade. Options whose email or final flags
    match neither form can't be kept exactly by the earlier code."""
    settings = dict(settings or {})
    stored = settings.get(SETTING)
    if stored is None:
        return None
    options = [entry for entry in stored if isinstance(entry, dict)]
    if options == _defaults(event_type):
        del settings[SETTING]
    else:
        settings[SETTING] = [entry['status'] for entry in options]
    return settings


def _defaults(event_type):
    return [{'status': status, 'notify': status in EMAILED, 'final': status in FINAL}
            for status in BY_EVENT_TYPE.get(event_type, ())]


def upgrade():
    bind = op.get_bind()
    for form_id, settings, event_type in _application_forms(bind):
        settings = upgraded(settings, event_type)
        if settings is not None:
            _save(bind, form_id, settings)


def downgrade():
    bind = op.get_bind()
    for form_id, settings, event_type in _application_forms(bind):
        settings = downgraded(settings, event_type)
        if settings is not None:
            _save(bind, form_id, settings)
