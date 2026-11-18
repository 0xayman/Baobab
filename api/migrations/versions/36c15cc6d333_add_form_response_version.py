"""Add form_response_version and form_response.version.

Revision ID: 36c15cc6d333
Revises: 5ae904193a05
Create Date: 2026-11-18 22:30:00.000000

"""

# revision identifiers, used by Alembic.
revision = '36c15cc6d333'
down_revision = '5ae904193a05'

from alembic import op
import sqlalchemy as sa


# Copies of the rules in app/forms/models.py (answer_is_blank) as they stood
# when this migration was written, so the backfilled snapshots match the ones
# the submit endpoint stores.
BOOLEAN_QUESTION_TYPES = ('single-checkbox',)


def _is_blank(question_type, value):
    if value is None:
        return True
    stripped = value.strip()
    if stripped == '':
        return True
    if question_type in BOOLEAN_QUESTION_TYPES:
        return stripped.lower() in ('false', '0', 'no')
    return False


def upgrade():
    op.create_table(
        'form_response_version',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('form_response_id', sa.Integer(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('submitted_timestamp', sa.DateTime(), nullable=False),
        sa.Column('answers', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['form_response_id'], ['form_response.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('form_response_id', 'version', name='uq_form_response_version'),
    )
    op.add_column('form_response',
                  sa.Column('version', sa.Integer(), nullable=False, server_default='0'))

    # Every submitted response gets version 1, holding its current answers.
    bind = op.get_bind()
    responses = bind.execute(sa.text(
        "SELECT id, submitted_timestamp, started_timestamp "
        "FROM form_response WHERE is_submitted ORDER BY id"
    )).fetchall()

    answers_by_response = {}
    answer_rows = bind.execute(sa.text(
        "SELECT a.response_id, a.question_id, a.value, q.type "
        "FROM form_answer a "
        "JOIN form_response r ON r.id = a.response_id "
        "JOIN form_question q ON q.id = a.question_id "
        "WHERE r.is_submitted AND a.is_active "
        "ORDER BY a.response_id, a.question_id, a.id"
    ))
    for response_id, question_id, value, question_type in answer_rows:
        if _is_blank(question_type, value):
            continue
        answers_by_response.setdefault(response_id, []).append(
            {'question_id': question_id, 'value': value})

    version_table = sa.table(
        'form_response_version',
        sa.column('form_response_id', sa.Integer()),
        sa.column('version', sa.Integer()),
        sa.column('submitted_timestamp', sa.DateTime()),
        sa.column('answers', sa.JSON()),
    )
    rows = [
        {
            'form_response_id': response_id,
            'version': 1,
            'submitted_timestamp': submitted_timestamp or started_timestamp,
            'answers': answers_by_response.get(response_id, []),
        }
        for response_id, submitted_timestamp, started_timestamp in responses
    ]
    if rows:
        op.bulk_insert(version_table, rows)
    op.execute("UPDATE form_response SET version = 1 WHERE is_submitted")


def downgrade():
    op.drop_column('form_response', 'version')
    op.drop_table('form_response_version')
