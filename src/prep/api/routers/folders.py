"""Folder listing for the dashboard's folder browser.

The listing is a POST although it changes nothing. A POST passes through
the Origin check (``prep.api.security``), so a page on another site cannot
ask for it, and its path travels in the body, not in a URL that ends up in
the access log.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from prep.api.envelope import ApiException, ok
from prep.core.folder_listing import FolderListingError, list_folder

router = APIRouter(tags=["folders"])


class ListFoldersRequest(BaseModel):
    # None or empty lists the home folder.
    path: str | None = None
    show_hidden: bool = False


@router.post("/folders/list")
def list_folders(req: ListFoldersRequest) -> dict[str, Any]:
    """List the folders inside a folder on the daemon's machine. Names only, no files."""
    try:
        return ok(list_folder(req.path, show_hidden=req.show_hidden))
    except FolderListingError as exc:
        raise ApiException(exc.status_code, exc.code, exc.message, hint=exc.hint) from exc
