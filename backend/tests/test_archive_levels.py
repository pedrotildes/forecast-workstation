import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import archive


def test_key_levels_cover_dynamics():
    levels = [1000, 925, 850, 700, 650, 600, 500, 400, 300, 250, 200]
    native = {"gh", "t", "u", "v", "r", "msl", "sp"}
    m = SimpleNamespace(levels=levels, native=native,
                        has=lambda n, lv=0: n in native and (not lv or lv in levels))
    keys = set(archive._keys(m, False))
    assert {("u", 300), ("r", 1000), ("gh", 400), ("t", 925), ("v", 250)} <= keys
    assert ("t", 600) in keys
    assert ("t", 650) not in keys and ("u", 200) not in keys


def test_products_use_the_archived_levels():
    from app.products import ARCHIVE_LEVELS
    assert list(ARCHIVE_LEVELS) == archive.KEY_LEVELS
