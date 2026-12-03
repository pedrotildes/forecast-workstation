"""Apoio aos testes da parte social dos avisos: eventos sintéticos e a fixture real de 3 dez."""
import datetime as dt
import json
from pathlib import Path

from app.alerts import areas

FIXTURES = Path(__file__).parent / "fixtures" / "alerts_social"


def codigo(nome: str) -> str:
    """Código IPMA da área com este nome (ex.: «Guarda» -> «GDA»)."""
    for code, a in areas.by_code().items():
        if a.name == nome:
            return code
    raise KeyError(nome)


def fixture(nome: str = "nevoeiro_3dez") -> dict:
    return json.loads((FIXTURES / f"{nome}.json").read_text(encoding="utf-8"))


def evento(phen, dias, areas, level, status="confirmado", eid=None) -> dict:
    """Evento mínimo no formato de state.json. ``areas``: nomes (ou códigos) de áreas, ou um
    dict nome -> probabilidade de laranja."""
    dias = [d if isinstance(d, str) else d.isoformat() for d in dias]
    if not isinstance(areas, dict):
        areas = {a: 0.7 for a in areas}
    eid = eid or f"{phen}-{dias[0].replace('-', '')}"
    out = {}
    for nome, p in areas.items():
        code = nome if nome in _codes() else codigo(nome)
        conf = level is not None and status == "confirmado"
        out[code] = {"status": level if conf else "vigilancia", "days": list(dias),
                     "conf_days": list(dias) if conf else [], "p_o": p,
                     "p_r": 0.7 if level == "vermelho" else 0.0, "p10": 0.0, "p50": 0.0,
                     "p90": 0.0, "max": 0.0, "thr_o": 0.0, "thr_r": 0.0,
                     "peak_day": dias[0], "prev_p_o": None, "det": {}}
    return {"id": eid, "phen": phen, "status": status, "level": level, "days": list(dias),
            "first_run": f"{dias[0]}T00:00:00", "confirmed_run": f"{dias[0]}T00:00:00",
            "last_run": f"{dias[0]}T00:00:00", "notified": None, "messages": [], "history": [],
            "areas": out}


def _codes():
    return areas.by_code()


def dia(n: int) -> str:
    """Dia n de dezembro de 2026, em ISO."""
    return dt.date(2026, 12, n).isoformat()
