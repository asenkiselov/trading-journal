"""Research and market tools (API-P0-006 to 008, 013; D8d-4, D8d-5).

Files go as base64, as the API takes them. A desk agent may also name files by path, but only
inside the one folder the trader gave with --files-dir; nothing else on disk is read.
"""

import base64
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from app.connector.client import Refused
from app.connector.reads import Symbol, stored
from app.connector.server import tool
from app.research.upload import MAX_FILE, MAX_FILES, MAX_REQUEST, AnalysisIn

FilePath = Annotated[str, Field(min_length=1, max_length=1024)]


class ResearchUpload(AnalysisIn):
    file_paths: list[FilePath] = Field(
        default_factory=list,
        max_length=MAX_FILES,
        description="Files inside the connector's --files-dir folder, relative or absolute.",
    )


def _inside(folder, given):
    """The real file a path names, only if it is in the folder (symlinks followed)."""
    if folder is None:
        raise ToolError(
            "Files by path need the connector started with --files-dir. "
            "Send the file as base64 in files instead."
        )
    path = Path(given)
    if ".." in path.parts:
        raise ToolError(f"{given}: paths with .. are not read.")
    try:
        real = (folder / path).resolve(strict=True)
    except (OSError, RuntimeError):
        raise ToolError(f"{given}: no such file in the files folder.") from None
    if not real.is_relative_to(folder) or not real.is_file():
        raise ToolError(f"{given}: only files inside the files folder are read.")
    return real


def _read(given, real):
    """At most MAX_FILE bytes, so a file that grows after the check is still refused."""
    try:
        with real.open("rb") as file:
            content = file.read(MAX_FILE + 1)
    except OSError:
        raise ToolError(f"{given}: the file could not be read.") from None
    if len(content) > MAX_FILE:
        raise ToolError(f"{given}: larger than {MAX_FILE // (1024 * 1024)} MB.")
    return content


def _from_disk(folder, paths, already):
    if already + len(paths) > MAX_FILES:
        raise ToolError(f"At most {MAX_FILES} files in one upload.")
    found = [(given, _inside(folder, given)) for given in paths]  # every path checked first
    files, total = [], 0
    for given, real in found:
        data = base64.b64encode(_read(given, real)).decode()
        total += len(data)
        if total > MAX_REQUEST:
            raise ToolError(f"The files come to more than {MAX_REQUEST // (1024 * 1024)} MB.")
        files.append({"name": real.name, "data": data})
    return files


def files_folder(files_dir):
    """The one folder agents may name files in: a real folder, not the disk or home itself."""
    if not files_dir:
        return None
    try:
        folder = Path(files_dir).resolve(strict=True)
    except (OSError, RuntimeError):
        raise Refused("The --files-dir folder does not exist.") from None
    if not folder.is_dir():
        raise Refused("--files-dir must be a folder.")
    # not the disk, home, or any folder holding home (which would expose ~/.ssh and the rest)
    if Path.home().resolve().is_relative_to(folder):
        raise Refused("--files-dir must be a folder for desk files, not the whole disk or home.")
    return folder


def register(server, api, files_dir):
    folder = files_folder(files_dir)

    @tool(
        server,
        "journal_upload_research",
        "POST",
        "/api/analyses",
        "Upload research or a market update",
        read_only=False,
        idempotent=True,
    )
    async def upload_research(upload: ResearchUpload) -> dict:
        """Uploads ticker research (subject "ticker", with symbol and type) or a daily or weekly
        market update (subject "market", with period, optional blocks). The same key adds a new
        version; sending the same content again saves nothing and says repeated. Files: PNG,
        JPEG, WebP or PDF, as base64 in files or by filePaths. shareWithEveryone only proposes
        sharing a market update: the trader decides whether to share it in the app."""
        body = upload.model_dump(
            mode="json", by_alias=True, exclude_unset=True, exclude={"file_paths"}
        )
        if upload.file_paths:
            sent = body.get("files", [])
            body["files"] = sent + _from_disk(folder, upload.file_paths, len(sent))
        return await api.call("POST", "/api/analyses", body)

    @tool(server, "journal_list_research", "GET", "/api/analyses", "List research", read_only=True)
    async def list_research(
        symbol: Symbol | None = None,
        plan_id: UUID | None = None,
        trade_id: UUID | None = None,
        subject: Literal["ticker", "market"] | None = None,
        period: Literal["daily", "weekly"] | None = None,
        type: Literal["setup", "news", "sentiment", "review", "other", "market"] | None = None,
        q: Annotated[str | None, Field(min_length=1, max_length=200)] = None,
    ) -> dict:
        """Research and market updates, newest first: your trader's own, plus market updates
        other traders chose to share (marked shared, read-only). q: up to 10 words, each of which
        must be in the latest version's title or text (case ignored); it combines with the
        other filters."""
        data = await api.call(
            "GET",
            "/api/analyses",
            params={
                "symbol": symbol,
                "planId": plan_id and str(plan_id),
                "tradeId": trade_id and str(trade_id),
                "subject": subject,
                "period": period,
                "type": type,
                "q": q,
            },
        )
        return stored(data)

    @tool(
        server,
        "journal_get_research",
        "GET",
        "/api/analyses/{analysis_id}",
        "Get research with its versions",
        read_only=True,
    )
    async def get_research(analysis_id: UUID) -> dict:
        """One research item or market update with every version, its text, blocks and files."""
        return stored(await api.call("GET", f"/api/analyses/{analysis_id}"))
