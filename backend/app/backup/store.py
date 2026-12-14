"""The backup folder. Only files with the app's own names are ever touched."""

import re
from datetime import UTC, datetime

KEEP = 30
# then which journal it is of, and whether files were missing when it was made
NAME = re.compile(r"journal-\d{8}-\d{6}-([0-9a-f]{8})(-partial)?\.tjbk")
PARTIAL = ".partial"


def new_name(journal, incomplete=False):
    ending = "-partial" if incomplete else ""
    return f"journal-{datetime.now(UTC):%Y%m%d-%H%M%S}-{journal}{ending}.tjbk"


def backups(folder):
    """Oldest first; the names carry the time."""
    if not folder or not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if NAME.fullmatch(p.name) and p.is_file())


def newest(folder):
    found = backups(folder)
    return found[-1] if found else None


def prune(folder, journal):
    """Only this journal's, and incomplete ones never push out complete ones."""
    for incomplete in (None, "-partial"):
        alike = [
            p for p in backups(folder) if NAME.fullmatch(p.name).groups() == (journal, incomplete)
        ]
        for old in alike[:-KEEP]:
            old.unlink(missing_ok=True)


def remove_partials(folder):
    """Left by a run that was cut off."""
    for path in folder.glob(f"journal-*{PARTIAL}"):
        path.unlink(missing_ok=True)
