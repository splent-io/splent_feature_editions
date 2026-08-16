"""Editions: the edition table, and the edition an event belongs to.

This feature owns ``edition`` and refines the base events feature's ``event``
table with an ``edition_id`` column (nullable, ON DELETE SET NULL). The column
is added by hand here because it lives on another feature's table; Alembic's
autogenerate for this feature only sees ``edition``.

Revision ID: ed0001_editions
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "ed0001_editions"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "edition",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=255), nullable=False),
        sa.Column("number", sa.Integer(), nullable=True),
        sa.Column("starts_on", sa.Date(), nullable=True),
        sa.Column("ends_on", sa.Date(), nullable=True),
        sa.Column("venue", sa.String(length=255), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("image", sa.String(length=512), nullable=True),
        sa.Column("registration_url", sa.String(length=512), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=True),
        sa.Column("published", sa.Boolean(), nullable=True),
        sa.Column("order", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_edition_slug", "edition", ["slug"], unique=True)
    op.create_index("ix_edition_is_current", "edition", ["is_current"], unique=False)

    op.add_column("event", sa.Column("edition_id", sa.Integer(), nullable=True))
    op.create_index("ix_event_edition_id", "event", ["edition_id"], unique=False)
    op.create_foreign_key(
        "fk_event_edition_id_edition",
        "event",
        "edition",
        ["edition_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint("fk_event_edition_id_edition", "event", type_="foreignkey")
    op.drop_index("ix_event_edition_id", table_name="event")
    op.drop_column("event", "edition_id")
    op.drop_index("ix_edition_is_current", table_name="edition")
    op.drop_index("ix_edition_slug", table_name="edition")
    op.drop_table("edition")
