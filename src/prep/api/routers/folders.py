"""Folder picking and listing for the dashboard.

Both endpoints are POSTs although they change nothing on disk: a POST passes
through ``OriginGuardMiddleware`` (``prep.api.security``) so cross-site pages
cannot call them, and paths travel in the JSON body rather than in URLs or
access logs.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from prep.api.disconnect import get_request_cancellation_token
from prep.api.envelope import ApiException, ok
from prep.core.folder_listing import FolderListingError, list_folder
from prep.core.folder_picker import pick_folder_native

router = APIRouter(tags=["folders"])


class ListFoldersRequest(BaseModel):
    # None or empty lists the home folder.
    path: str | None = None
    show_hidden: bool = False


class PickFolderRequest(BaseModel):
    initial_path: str | None = None
    directory: bool = True
    prompt: str | None = None


@router.post("/folders/pick")
async def pick_folder(req: PickFolderRequest, request: Request) -> dict[str, Any]:
    """Open the host OS's native folder/file picker (Finder, Explorer, Zenity/KDialog)."""
    client_host = request.client.host if request.client else None
    origin = request.headers.get("origin")
    result = await pick_folder_native(
        req.initial_path,
        directory=req.directory,
        prompt=req.prompt,
        client_host=client_host,
        origin=origin,
        cancel_token=get_request_cancellation_token(request),
    )
    return ok(result)


@router.post("/folders/list")
def list_folders(req: ListFoldersRequest) -> dict[str, Any]:
    """List the folders inside a folder on the daemon's machine. Names only, no files."""
    try:
        return ok(list_folder(req.path, show_hidden=req.show_hidden))
    except FolderListingError as exc:
        raise ApiException(exc.status_code, exc.code, exc.message, hint=exc.hint) from exc
