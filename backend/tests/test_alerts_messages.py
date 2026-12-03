"""Telegram alert texts: the IPMA line with yellow-only warnings and the downgrade update."""
from app.alerts import messages as M


def _yellow(area):
    return {"type": "Nevoeiro", "level": "yellow", "area": area,
            "start": "2026-12-03T07:26", "end": "2026-12-04T12:00"}


def _fog_event(areas, level=None):
    return {"id": "nevoeiro-20261201", "phen": "nevoeiro", "status": "confirmado", "level": level,
            "days": ["2026-12-03"], "last_run": "2026-12-02T12:00:00", "areas": areas,
            "history": [], "messages": []}


def _gda(status, p_o):
    return {"status": status, "days": ["2026-12-03"], "conf_days": [], "p_o": p_o, "p_r": 0.0,
            "p10": 0.0, "p50": 72.0, "p90": 96.0, "max": 96.0, "thr_o": 72.0, "thr_r": 96.0,
            "peak_day": "2026-12-03", "prev_p_o": 0.86,
            "det": {"ecmwf": {"v": 0.0, "lev": 0, "near": False, "near_r": False},
                    "gfs": {"v": 0.0, "lev": 0, "near": False, "near_r": False},
                    "icon_eu": {"v": 72.0, "lev": 1, "near": True, "near_r": False}}}


def test_official_line_so_amarelo():
    ev = _fog_event({"GDA": _gda("vigilancia", 0.5)})
    line = M._official_line(ev, [_yellow("BGC"), _yellow("GDA")])
    assert line == "IPMA: aviso amarelo em Bragança, Guarda (ainda sem laranja ou vermelho)."


def test_official_line_sem_avisos():
    ev = _fog_event({"GDA": _gda("vigilancia", 0.5)})
    assert M._official_line(ev, []) == "IPMA: ainda sem aviso laranja ou vermelho para este fenómeno."


def test_atualizacao_desce_para_vigilancia():
    ev = _fog_event({"GDA": _gda("vigilancia", 0.5)})
    txt = M.event_text(ev, "atualizacao", [_yellow("BGC"), _yellow("GDA")])
    lines = txt.split("\n")
    assert lines[0] == "🌫️ <b>ATUALIZAÇÃO · desceu para vigilância · Nevoeiro persistente</b>"
    assert "Centro" in lines[1] and not lines[1].rstrip().endswith("·")
    i = lines.index("<b>Porquê esta certeza</b>")
    assert lines[i + 1].strip() and "Guarda" in lines[i + 1]
    assert "aviso ." not in txt


def test_evento_confirmado_cabecalho_inalterado():
    a = _gda("laranja", 0.9)
    ev = _fog_event({"GDA": a}, level="laranja")
    txt = M.event_text(ev, "atualizacao", [])
    assert txt.split("\n")[0] == "🌫️ <b>ATUALIZAÇÃO LARANJA · Nevoeiro persistente</b>"


def test_atualizacao_sem_areas():
    ev = _fog_event({})
    txt = M.event_text(ev, "atualizacao", [_yellow("GDA")])
    lines = txt.split("\n")
    assert "Valores previstos" not in txt and "Porquê esta certeza" not in txt
    assert not lines[1].rstrip().endswith("·")
    assert "IPMA:" in txt
