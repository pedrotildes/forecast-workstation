"""Saving exported files (3-D view: PNG, MP4, HTML).

Inside the packaged app (pywebview) the browser cannot download blobs, so the page sends the
bytes to the server, which asks for the destination with the native «Guardar» dialog.
In a normal browser (development) the page downloads the file itself.
"""
from __future__ import annotations

import os
from pathlib import Path


def is_desktop() -> bool:
    return os.environ.get("FORECAST_DESKTOP") == "1"


def ask_path(name: str) -> str | None:
    """Native save dialog (pywebview); None when the user cancels."""
    import webview
    res = webview.windows[0].create_file_dialog(webview.FileDialog.SAVE, save_filename=name)
    if not res:
        return None
    return res if isinstance(res, str) else res[0]


def write(path: str, data: bytes) -> None:
    p = Path(path)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(p)
