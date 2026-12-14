"""The parsed rows and what the user decided about them. The file itself is not kept."""

import uuid

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


def _id():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _owner():
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class ImportRow(Base):
    __tablename__ = "import_rows"
    __table_args__ = (UniqueConstraint("owner_id", "key", name="uq_import_rows_key"),)

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    key: Mapped[str] = mapped_column(String(150))
    number: Mapped[int]
    # a row that is not in the file uploaded last is put aside, with what was decided on it
    present: Mapped[bool] = mapped_column(default=True, server_default="true")
    data: Mapped[dict] = mapped_column(JSON)
    decision: Mapped[str | None] = mapped_column(String(8))  # link or skip
    links: Mapped[list | None] = mapped_column(JSON(none_as_null=True))
    skip_note: Mapped[str | None] = mapped_column(String(500))
    # the trade note as the import last wrote it, so that a later row can be added to it
    note_written: Mapped[str | None] = mapped_column(Text)


class ImportSetup(Base):
    """What one setup text of the workbook means."""

    __tablename__ = "import_setup_map"
    __table_args__ = (UniqueConstraint("owner_id", "text", name="uq_import_setup_text"),)

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    text: Mapped[str] = mapped_column(String(200))
    setup_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("setups.id", ondelete="SET NULL"))
    no_plan: Mapped[bool] = mapped_column(default=False, server_default="false")
