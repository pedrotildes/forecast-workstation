"""Pasta das receitas do utilizador, exemplos incluídos, duplicação e editor."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .. import config
from .header import Info, parse_header

VSCODE_MAC = "/Applications/Visual Studio Code.app"
_FOLDER_NAME = "Receitas Forecast"


def _platform() -> str:
    return sys.platform


def _documents_dir() -> Path:
    if _platform().startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("d1", ctypes.c_ulong), ("d2", ctypes.c_ushort),
                            ("d3", ctypes.c_ushort), ("d4", ctypes.c_ubyte * 8)]

            # {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
            g = GUID(0xFDD39AD0, 0x238F, 0x46AF,
                     (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
            out = ctypes.c_wchar_p()
            res = ctypes.windll.shell32.SHGetKnownFolderPath(  # type: ignore[attr-defined]
                ctypes.byref(g), 0, None, ctypes.byref(out))
            if res == 0 and out.value:
                p = Path(out.value)
                ctypes.windll.ole32.CoTaskMemFree(out)  # type: ignore[attr-defined]
                return p
        except Exception:
            pass
    return Path.home() / "Documents"


def recipes_dir() -> Path:
    env = os.environ.get("FORECAST_RECEITAS")
    if env:
        return Path(env).expanduser()
    return _documents_dir() / _FOLDER_NAME


def examples_dir() -> Path:
    return config.ROOT / "receitas"


def _example_files() -> list[Path]:
    ex = examples_dir()
    if not ex.is_dir():
        return []
    return sorted(p for p in ex.iterdir() if p.is_file() and not p.name.startswith("."))


def ensure_folder() -> Path:
    d = recipes_dir()
    if d.exists():
        return d
    d.mkdir(parents=True)
    for f in _example_files():
        shutil.copy2(f, d / f.name)
    return d


def restore_examples() -> list[str]:
    d = recipes_dir()
    d.mkdir(parents=True, exist_ok=True)
    copied = []
    for f in _example_files():
        if not (d / f.name).exists():
            shutil.copy2(f, d / f.name)
            copied.append(f.name)
    return copied


def list_recipes() -> list[Info]:
    d = ensure_folder()
    out = []
    for p in d.glob("*.py"):
        if p.name.startswith(("_", ".")) or not p.is_file():   # «._x.py»: AppleDouble do macOS
            continue
        out.append(parse_header(p.read_text(encoding="utf-8", errors="replace"), p.stem))
    return sorted(out, key=lambda i: i.nome.casefold())


def recipe_path(rid: str) -> Path:
    d = recipes_dir().resolve()
    if not rid or "/" in rid or "\\" in rid or rid in (".", ".."):
        raise KeyError(rid)
    p = (d / f"{rid}.py").resolve()
    if p.parent != d or not p.is_file():
        raise KeyError(rid)
    return p


def duplicate(rid: str) -> str:
    src = recipe_path(rid)
    d = src.parent
    new = f"{rid} (cópia)"
    n = 2
    while (d / f"{new}.py").exists():
        new = f"{rid} (cópia {n})"
        n += 1
    text = src.read_text(encoding="utf-8")
    text, k = re.subn(r"^(#\s*Receita:[ \t]*)(.*?)[ \t]*$", r"\1\2 (cópia)",
                      text, count=1, flags=re.M)
    if k == 0:
        text = f"# Receita: {rid} (cópia)\n" + text
    (d / f"{new}.py").write_text(text, encoding="utf-8")
    return new


def editor_command(path: Path) -> list[str]:
    env = os.environ.get("FORECAST_EDITOR")
    if env:
        return [env, str(path)]
    plat = _platform()
    if plat == "darwin":
        if Path(VSCODE_MAC).exists():
            return ["open", "-a", "Visual Studio Code", str(path)]
        return ["open", "-t", str(path)]
    if plat.startswith("win"):
        code = shutil.which("code")
        return [code, str(path)] if code else ["notepad", str(path)]
    for name in ("code", "gedit", "kate", "mousepad", "xed", "nano"):
        found = shutil.which(name)
        if found:
            return [found, str(path)]
    return ["xdg-open", str(path)]


def open_in_editor(rid: str) -> None:
    subprocess.Popen(editor_command(recipe_path(rid)))


def open_folder() -> None:
    d = str(ensure_folder())
    plat = _platform()
    cmd = ["open", d] if plat == "darwin" else ["explorer", d] if plat.startswith("win") \
        else ["xdg-open", d]
    subprocess.Popen(cmd)
