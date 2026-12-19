"""Turn the after_first_submit and after_decision question settings into
visibility conditions.

A question that waited for its response's first submission gets the condition
{"submitted_before": true}, and one that waited for a decision gets
{"decision_in": [...]}. They are added to the question's visibility
expression, alongside any tag rule it already has, and the settings are
removed.

Revision ID: d2b7c93e5f14
Revises: c6e1f48a2d90
Create Date: 2026-12-15 00:15:23.000000

"""

# revision identifiers, used by Alembic.
revision = 'd2b7c93e5f14'
down_revision = 'c6e1f48a2d90'

import json

from alembic import op
import sqlalchemy as sa

AFTER_FIRST_SUBMIT = 'after_first_submit'
AFTER_DECISION = 'after_decision'
SUBMITTED_BEFORE = 'submitted_before'
DECISION_IN = 'decision_in'


def _questions(bind):
    return bind.execute(sa.text(
        "SELECT id, settings, tag_expression FROM form_question"
    )).fetchall()


def _save(bind, question_id, settings, expression):
    bind.execute(
        sa.text("UPDATE form_question SET settings = CAST(:settings AS json), "
                "tag_expression = CAST(:expression AS json) WHERE id = :id"),
        {'settings': json.dumps(settings) if settings else None,
         'expression': json.dumps(expression) if expression else None,
         'id': question_id})


def _written_by_upgrade(condition):
    return isinstance(condition, dict) and (
        condition == {SUBMITTED_BEFORE: True}
        or (set(condition) == {DECISION_IN} and bool(condition[DECISION_IN])))


def upgrade():
    bind = op.get_bind()
    for question_id, settings, expression in _questions(bind):
        if not isinstance(settings, dict):
            continue
        if AFTER_FIRST_SUBMIT not in settings and AFTER_DECISION not in settings:
            continue
        conditions = [expression] if expression else []
        if settings.get(AFTER_FIRST_SUBMIT):
            conditions.append({SUBMITTED_BEFORE: True})
        if settings.get(AFTER_DECISION):
            conditions.append({DECISION_IN: list(settings[AFTER_DECISION])})
        settings = {key: value for key, value in settings.items()
                    if key not in (AFTER_FIRST_SUBMIT, AFTER_DECISION)}
        if len(conditions) > 1:
            expression = {'operator': 'AND', 'conditions': conditions}
        elif conditions:
            expression = conditions[0]
        _save(bind, question_id, settings, expression)


def downgrade():
    bind = op.get_bind()
    for question_id, settings, expression in _questions(bind):
        # Only the shapes upgrade() writes are turned back: one of its
        # conditions alone, or an AND group that holds them.
        if _written_by_upgrade(expression):
            found, rest = [expression], []
        elif isinstance(expression, dict) and expression.get('operator') == 'AND':
            conditions = expression.get('conditions') or []
            found = [c for c in conditions if _written_by_upgrade(c)]
            rest = [c for c in conditions if not _written_by_upgrade(c)]
        else:
            continue
        if not found:
            continue
        settings = dict(settings or {})
        for condition in found:
            if SUBMITTED_BEFORE in condition:
                settings[AFTER_FIRST_SUBMIT] = True
            else:
                settings[AFTER_DECISION] = list(condition[DECISION_IN])
        if len(rest) > 1:
            expression = {'operator': 'AND', 'conditions': rest}
        else:
            expression = rest[0] if rest else None
        _save(bind, question_id, settings, expression)
