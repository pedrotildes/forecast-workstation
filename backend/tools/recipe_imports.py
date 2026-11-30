"""Lista os módulos de topo que os ``.py`` de uma pasta importam (um por linha, ordenados).

Uso: ``python tools/recipe_imports.py <pasta> > tests/data/recipe_imports.txt``

Só lê os ficheiros com ``ast`` (nunca os corre) e só escreve nomes de módulos. Ficam de fora
os módulos que a aplicação não inclui de propósito, os imports relativos e os módulos locais
da própria pasta (``helpers.py`` → ``helpers``). Os ficheiros que não se conseguem analisar
são ignorados, com um aviso em ``stderr``.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

# Não incluídos na aplicação de propósito (rede, notebooks, descargas de dados de teste)...
EXCLUDED = {"siphon", "IPython", "ipywidgets", "cdsapi", "pooch", "boto3",
            # ...nem fora de requirements.txt: só os usam exemplos da galeria que leem
            # ficheiros próprios (NetCDF da UCAR, shapefiles do SPC/NHC).
            "geopandas", "netCDF4"}


def local_modules(folder: Path) -> set[str]:
    names = {p.stem for p in folder.rglob("*.py")}
    names |= {p.parent.name for p in folder.rglob("__init__.py")}
    return names


def imports_of(source: str) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return found


def scan(folder: Path) -> list[str]:
    found: set[str] = set()
    for f in sorted(folder.rglob("*.py")):
        try:
            found |= imports_of(f.read_text(encoding="utf-8", errors="replace"))
        except (SyntaxError, ValueError) as e:
            print(f"[recipe_imports] ignorado {f.name}: {e}", file=sys.stderr)
    return sorted(found - EXCLUDED - local_modules(folder))


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("uso: recipe_imports.py <pasta>", file=sys.stderr)
        return 2
    print("\n".join(scan(Path(argv[0]).expanduser())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
