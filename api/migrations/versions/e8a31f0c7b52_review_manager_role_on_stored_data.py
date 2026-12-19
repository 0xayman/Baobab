"""Carry the review manager role's name to stored roles and form settings.

The role is stored by name in event_role.role and in the form setting
notify_roles_on_submit. Rows holding the name 'submissions-editor' grant
nothing and notify nobody, so they are renamed to 'review-manager'.

Revision ID: e8a31f0c7b52
Revises: d2b7c93e5f14
Create Date: 2026-12-15 00:30:58.000000

"""

# revision identifiers, used by Alembic.
revision = 'e8a31f0c7b52'
down_revision = 'd2b7c93e5f14'

import json

from alembic import op
import sqlalchemy as sa

SETTING = 'notify_roles_on_submit'
SUBMISSIONS_EDITOR = 'submissions-editor'
REVIEW_MANAGER = 'review-manager'


def _rename(old, new):
    bind = op.get_bind()
    # Someone holding both names in an event keeps one row.
    bind.execute(sa.text(
        "DELETE FROM event_role WHERE role = :old AND EXISTS ("
        "SELECT 1 FROM event_role other WHERE other.role = :new "
        "AND other.user_id = event_role.user_id AND other.event_id = event_role.event_id)"
    ), {'old': old, 'new': new})
    bind.execute(sa.text("UPDATE event_role SET role = :new WHERE role = :old"), {'old': old, 'new': new})

    forms = bind.execute(sa.text("SELECT id, settings FROM form WHERE settings IS NOT NULL")).fetchall()
    for form_id, settings in forms:
        if isinstance(settings, str):
            settings = json.loads(settings)
        roles = settings.get(SETTING) if isinstance(settings, dict) else None
        if not isinstance(roles, list) or old not in roles:
            continue
        renamed = []
        for role in roles:
            role = new if role == old else role
            if role not in renamed:
                renamed.append(role)
        settings = dict(settings)
        settings[SETTING] = renamed
        bind.execute(sa.text("UPDATE form SET settings = CAST(:settings AS json) WHERE id = :id"),
                     {'settings': json.dumps(settings), 'id': form_id})


def upgrade():
    _rename(SUBMISSIONS_EDITOR, REVIEW_MANAGER)


def downgrade():
    _rename(REVIEW_MANAGER, SUBMISSIONS_EDITOR)
