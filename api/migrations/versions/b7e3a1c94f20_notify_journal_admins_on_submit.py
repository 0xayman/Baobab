"""Email journal admins on submit through notify_roles_on_submit.

Journal application forms that don't set notify_roles_on_submit get
["admin"], so their event admins keep being emailed when a paper is
submitted.

Revision ID: b7e3a1c94f20
Revises: 45d156615d1d
Create Date: 2026-11-19 02:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'b7e3a1c94f20'
down_revision = '45d156615d1d'

import json

from alembic import op
import sqlalchemy as sa

SETTING = 'notify_roles_on_submit'


def _journal_application_forms(bind):
    return bind.execute(sa.text(
        "SELECT form.id, form.settings FROM form JOIN event ON event.id = form.event_id "
        "WHERE event.event_type = 'JOURNAL' AND form.form_type = 'application'"
    )).fetchall()


def _save(bind, form_id, settings):
    bind.execute(sa.text("UPDATE form SET settings = CAST(:settings AS json) WHERE id = :id"),
                 {'settings': json.dumps(settings), 'id': form_id})


def upgrade():
    bind = op.get_bind()
    for form_id, settings in _journal_application_forms(bind):
        settings = dict(settings or {})
        if SETTING in settings:
            continue
        settings[SETTING] = ['admin']
        _save(bind, form_id, settings)


def downgrade():
    bind = op.get_bind()
    for form_id, settings in _journal_application_forms(bind):
        settings = dict(settings or {})
        if settings.get(SETTING) != ['admin']:
            continue
        del settings[SETTING]
        _save(bind, form_id, settings)
