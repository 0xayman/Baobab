"""Move lock_until_revision into the decision options.

lock_until_revision listed the decisions that reopen a submitted paper for its
author. Each decision option now says so itself with reopens_for_author, and a
form is locked when any of its options reopens. A listed decision the form
doesn't offer is added as an option that reopens (not emailed, not final):
dropping it would leave a form whose list matched none of its options, which
was locked, with no reopening option and so no lock at all.

Revision ID: a7c4e2d19b63
Revises: f3a9d27c5b81
Create Date: 2026-12-19 15:39:32.000000

"""

# revision identifiers, used by Alembic.
revision = 'a7c4e2d19b63'
down_revision = 'f3a9d27c5b81'

import json

from alembic import op
import sqlalchemy as sa

LOCK = 'lock_until_revision'
OPTIONS = 'decision_options'
REOPENS = 'reopens_for_author'


def _application_forms(bind):
    return bind.execute(sa.text(
        "SELECT id, settings FROM form WHERE form_type = 'application'")).fetchall()


def _save(bind, form_id, settings):
    bind.execute(sa.text("UPDATE form SET settings = CAST(:settings AS json) WHERE id = :id"),
                 {'settings': json.dumps(settings), 'id': form_id})


def moved(settings):
    """`settings` with lock_until_revision moved into the decision options,
    or None when there is nothing to move."""
    settings = dict(settings or {})
    if LOCK not in settings:
        return None
    reopening = list(settings.pop(LOCK) or [])
    options = [
        dict(entry, **{REOPENS: entry.get('status') in reopening})
        if isinstance(entry, dict) else entry
        for entry in settings.get(OPTIONS) or []]
    offered = {entry.get('status') for entry in options if isinstance(entry, dict)}
    for status in reopening:
        if status not in offered:
            options.append({'status': status, 'notify': False, 'final': False, REOPENS: True})
            offered.add(status)
    settings[OPTIONS] = options
    return settings


def upgrade():
    bind = op.get_bind()
    for form_id, settings in _application_forms(bind):
        settings = moved(settings)
        if settings is not None:
            _save(bind, form_id, settings)


def downgrade():
    bind = op.get_bind()
    for form_id, settings in _application_forms(bind):
        settings = dict(settings or {})
        options = [entry for entry in settings.get(OPTIONS) or [] if isinstance(entry, dict)]
        if not any(REOPENS in entry for entry in options):
            continue
        reopening = [entry['status'] for entry in options if entry.get(REOPENS)]
        settings[OPTIONS] = [{k: v for k, v in entry.items() if k != REOPENS} for entry in options]
        if reopening:
            settings[LOCK] = reopening
        _save(bind, form_id, settings)
