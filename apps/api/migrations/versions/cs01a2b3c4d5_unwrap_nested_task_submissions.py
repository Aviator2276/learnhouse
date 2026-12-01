"""Unwrap task answers that a manual grade nested inside a submission copy

Upstream's code-task grading screen saved the whole submission record as the
answer when a teacher graded by hand, which moved the learner's code one level
down where nothing finds it. This restores those answers in place. Rows that
were not affected are left untouched. Data only: no schema change.

Fork-only migration, chained after the fork's email notification one.

Revision ID: cs01a2b3c4d5
Revises: en01a2b3c4d5
Create Date: 2026-12-01 00:00:00.000000
"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'cs01a2b3c4d5'
down_revision: Union[str, None] = 'en01a2b3c4d5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Same rule as src/services/courses/activities/code_submission_guard.py, kept
# here so the migration never changes with the application code.
_RECORD_MARKERS = ('assignment_task_submission_uuid', 'task_submission')
_MAX_DEPTH = 10


def _unwrap(data):
    depth = 0
    while (
        isinstance(data, dict)
        and all(key in data for key in _RECORD_MARKERS)
        and isinstance(data['task_submission'], dict)
        and depth != _MAX_DEPTH
    ):
        data = data['task_submission']
        depth += 1
    return data


def upgrade() -> None:
    bind = op.get_bind()
    table = sa.table(
        'assignmenttasksubmission',
        sa.column('id', sa.Integer()),
        sa.column('task_submission', sa.JSON()),
    )
    # Only rows whose answer has both marker keys can be affected; the text
    # filter keeps this a cheap pass on large tables.
    rows = bind.execute(
        sa.select(table.c.id, table.c.task_submission).where(
            sa.cast(table.c.task_submission, sa.Text()).like('%assignment_task_submission_uuid%')
        )
    ).all()
    for row_id, answer in rows:
        if isinstance(answer, str):
            answer = json.loads(answer)
        fixed = _unwrap(answer)
        if fixed is not answer:
            bind.execute(sa.update(table).where(table.c.id == row_id).values(task_submission=fixed))


def downgrade() -> None:
    # The nested copies held no information the unwrapped answer lacks.
    pass
