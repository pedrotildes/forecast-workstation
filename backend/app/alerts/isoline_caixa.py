# Cópia de ~/Projetos/Isoline/publicador/publicador/caixa.py — não editar aqui; voltar a copiar quando o publicador mudar.
"""Contrato da caixa: as apps copiam este ficheiro. Só biblioteca-padrão."""
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path


def _base() -> Path:
    env = os.environ.get("ISOLINE_DIR")
    return Path(env) if env else Path.home() / "Library" / "Application Support" / "Isoline"


def _entregar(id_: str, caixa: Path | None, escrever) -> Path:
    caixa = Path(caixa) if caixa is not None else _base() / "caixa"
    caixa.mkdir(parents=True, exist_ok=True)
    tmp = caixa / f".{id_}.{os.getpid()}"
    final = caixa / id_
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    try:
        escrever(tmp)
        os.rename(tmp, final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return final


def propor(proposta: dict, ficheiros: dict[str, Path], caixa: Path | None = None) -> Path:
    """Escreve a proposta na caixa; o publicador só a vê depois do rename final."""
    def escrever(pasta: Path) -> None:
        for nome, origem in ficheiros.items():
            shutil.copyfile(origem, pasta / nome)
        (pasta / "proposta.json").write_text(
            json.dumps(proposta, ensure_ascii=False, indent=2), encoding="utf-8")

    return _entregar(proposta["id"], caixa, escrever)


def retirar(origem: str, serie: str, motivo: str, caixa: Path | None = None) -> Path:
    agora = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    id_ = f"{origem}.{serie}.retirar.{agora}"
    pedido = {"versao": 1, "acao": "retirar", "origem": origem, "serie": serie, "motivo": motivo}

    def escrever(pasta: Path) -> None:
        (pasta / "proposta.json").write_text(
            json.dumps(pedido, ensure_ascii=False, indent=2), encoding="utf-8")

    return _entregar(id_, caixa, escrever)


def publicadas(serie: str, base: Path | None = None) -> list[dict]:
    base = Path(base) if base is not None else _base()
    try:
        dados = json.loads((base / "publicadas.json").read_text(encoding="utf-8"))
        return list(dados.get("series", {}).get(serie, []))
    except (OSError, ValueError, AttributeError):
        return []
