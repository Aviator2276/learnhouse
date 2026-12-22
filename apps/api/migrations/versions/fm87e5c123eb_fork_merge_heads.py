"""Merge the fork's migrations with upstream's (cs01a2b3c4d5, m7c9o1r3g5s2)

Written by .fork/merge_migration_heads.py during an upstream sync. Empty on
purpose: it only joins the two lines so the graph has a single head again.

Revision ID: fm87e5c123eb
Revises: cs01a2b3c4d5, m7c9o1r3g5s2
"""
from typing import Sequence, Union

revision: str = 'fm87e5c123eb'
down_revision: Union[str, Sequence[str], None] = ('cs01a2b3c4d5', 'm7c9o1r3g5s2')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
