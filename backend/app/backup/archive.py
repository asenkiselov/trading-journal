"""One encrypted file holding the database dump, the files and a manifest.

Nothing unencrypted is written to disk on the way. The dump and the manifest read one
database snapshot. Writes to the journal wait only while that snapshot is taken and the
files are linked aside, not while the backup is written.
"""

import hashlib
import io
import json
import os
import re
import shutil
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.backup import dump, manifest
from app.backup.cipher import DecryptReader, EncryptWriter
from app.backup.errors import BackupError
from app.journal import store
from app.journal.models import Attachment
from app.models import User
from app.research.models import AnalysisFile
from app.sync.models import RawReport

FOLDERS = ("attachments", "reports", "research")
DUMP, MANIFEST = "db.dump", "manifest.json"
STAGING = ".backup-"
SAFE_NAME = re.compile(r"(attachments|reports|research)(/[A-Za-z0-9_-][A-Za-z0-9._-]*)+")


def safe(name):
    """Only the journal's own folders, with plain names all the way down."""
    return bool(SAFE_NAME.fullmatch(name))


def _add(tar, name, content):
    member = tarfile.TarInfo(name)
    member.size, member.mode = len(content), 0o600
    tar.addfile(member, io.BytesIO(content))


def _link_aside(root, staging):
    """A second name for each file, so that removing one now does not lose it here.

    Files the app never made, such as Finder's .DS_Store, are left out.
    """
    for folder in FOLDERS:
        for path in sorted((root / folder).rglob("*")):
            name = path.relative_to(root).as_posix()
            if path.is_file() and not path.is_symlink() and safe(name):
                (staging / name).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                os.link(path, staging / name)


def create(engine, settings, passphrase, target):
    """Write the backup to `target`, which must not exist. Return its manifest."""
    settings.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    for left in settings.data_dir.glob(f"{STAGING}*"):
        shutil.rmtree(left, ignore_errors=True)
    staging = Path(tempfile.mkdtemp(prefix=STAGING, dir=settings.data_dir))
    try:
        return _create(engine, settings, passphrase, target, staging)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _create(engine, settings, passphrase, target, staging):
    with Session(engine) as db:
        with Session(engine) as guard:
            # writers take the same locks, so the snapshot and the files belong together
            for owner_id in guard.scalars(select(User.id).order_by(User.id)).all():
                store.lock(guard, owner_id, shared=True)
            db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            snapshot = db.scalar(text("select pg_export_snapshot()"))
            _link_aside(settings.data_dir, staging)
        first = db.scalar(select(User.id).order_by(User.created_at, User.id).limit(1))
        about = {
            "format": 1,
            "made": datetime.now(UTC).isoformat(),
            "journal": first.hex[:8] if first else None,
            "version": db.scalar(text("select version_num from alembic_version")),
            "counts": manifest.counts(db.connection()) | {"sessions": 0},
            "totals": manifest.totals(db),
        }
        referenced = dict(db.execute(select(Attachment.name, Attachment.content_hash)).all())
        referenced |= dict(db.execute(select(RawReport.path, RawReport.sha256)).all())
        # a backup before the upgrade runs this code on tables made before research existed
        if inspect(db.connection()).has_table(AnalysisFile.__tablename__):
            found = select(AnalysisFile.stored_name, AnalysisFile.content_hash)
            referenced |= dict(db.execute(found).all())
        database = dump.dump(settings, snapshot)
    made = False
    try:
        handle = os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb")
        made = True
        with handle:
            writer = EncryptWriter(handle, passphrase)
            hashes = {}
            with tarfile.open(fileobj=writer, mode="w|") as tar:
                _add(tar, DUMP, database)
                for path in sorted(p for p in staging.rglob("*") if p.is_file()):
                    name = path.relative_to(staging).as_posix()
                    content = path.read_bytes()
                    hashes[name] = hashlib.sha256(content).hexdigest()
                    _add(tar, name, content)
                about["files"] = hashes
                # gone, or no longer what was stored
                about["missing"] = sorted(n for n, h in referenced.items() if hashes.get(n) != h)
                _add(tar, MANIFEST, json.dumps(about).encode())
            writer.close()
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        if made:
            target.unlink(missing_ok=True)
        raise
    return about


def members(path, passphrase):
    """(name, content) for each entry, then a check that the file ends as it should."""
    with path.open("rb") as handle:
        reader = DecryptReader(handle, passphrase)
        try:
            with tarfile.open(fileobj=reader, mode="r|") as tar:
                for member in tar:
                    if not member.isfile():
                        raise BackupError("The backup holds something that is not a file.")
                    yield member.name, tar.extractfile(member).read()
        except tarfile.TarError:
            raise BackupError("The backup is damaged.") from None
        reader.finish()


def verify(path, passphrase):
    """Read all of it and check every file against the manifest, which is returned."""
    hashes, about = {}, None
    for name, content in members(path, passphrase):
        if name == MANIFEST:
            about = json.loads(content)
        elif name != DUMP:
            if not safe(name):
                raise BackupError("The backup holds a file with an unexpected name.")
            hashes[name] = hashlib.sha256(content).hexdigest()
    if about is None or about["files"] != hashes:
        raise BackupError("The backup does not match its own list of files.")
    return about
