"""``tools/recipe_imports.py``: lista dos módulos de topo que os ``.py`` de uma pasta importam."""
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "recipe_imports.py"
LIST = Path(__file__).resolve().parent / "data" / "recipe_imports.txt"


def run_tool(folder: Path) -> list[str]:
    out = subprocess.run([sys.executable, str(TOOL), str(folder)], check=True,
                         capture_output=True, text=True).stdout
    return out.splitlines()


def test_lists_top_level_modules(tmp_path):
    (tmp_path / "helpers.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "exemplo.py").write_text(
        "import numpy as np\n"
        "from metpy.plots import SkewT\n"
        "import siphon\n"
        "import helpers\n", encoding="utf-8")
    assert run_tool(tmp_path) == ["metpy", "numpy"]


def test_ignores_relative_imports_and_unparsable_files(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "a.py").write_text("from . import b\nimport os.path\nfrom pandas import DataFrame\n",
                              encoding="utf-8")
    (tmp_path / "partido.py").write_text("def (:\n", encoding="utf-8")
    assert run_tool(tmp_path) == ["os", "pandas"]


def test_committed_list_holds_only_module_names():
    names = LIST.read_text(encoding="utf-8").splitlines()
    assert names == sorted(set(names)) and names
    assert all(n.isidentifier() for n in names)
    assert not {"siphon", "IPython", "ipywidgets", "cdsapi", "pooch", "boto3"} & set(names)
    assert {"metpy", "matplotlib", "numpy"} <= set(names)
