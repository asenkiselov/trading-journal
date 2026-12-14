"""Workbook import: the parsed rows and what the user decided."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = depends_on = None


def owner():
    return sa.Column(
        "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def upgrade():
    op.create_table(
        "import_rows",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("key", sa.String(150), nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("present", sa.Boolean, server_default="true", nullable=False),
        sa.Column("data", sa.JSON, nullable=False),
        sa.Column("decision", sa.String(8), nullable=True),
        sa.Column("links", sa.JSON, nullable=True),
        sa.Column("skip_note", sa.String(500), nullable=True),
        sa.Column("note_written", sa.Text, nullable=True),
        sa.UniqueConstraint("owner_id", "key", name="uq_import_rows_key"),
    )
    op.create_table(
        "import_setup_map",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("text", sa.String(200), nullable=False),
        sa.Column(
            "setup_id", sa.Uuid, sa.ForeignKey("setups.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("no_plan", sa.Boolean, server_default="false", nullable=False),
        sa.UniqueConstraint("owner_id", "text", name="uq_import_setup_text"),
    )
    for table in ("import_rows", "import_setup_map"):
        op.create_index(f"ix_{table}_owner_id", table, ["owner_id"])


def downgrade():
    op.drop_table("import_setup_map")
    op.drop_table("import_rows")
