"""O motor das propostas da isoline.earth (alerts/social/motor.py) e a ligação ao serviço
(alerts/__main__.py: cycle, /proposta, proposta, agora).

Nunca toca no ALERTS_DIR verdadeiro, na caixa verdadeira, na rede nem nos dados dos modelos:
a caixa e o publicadas.json ficam numa pasta temporária, e o registo das entregas, os registos
dos dias da verificação e as figuras são substituídos."""
import asyncio
import copy
import datetime as dt
import json
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from alerts_social_helpers import dia, evento, fixture
from app.alerts import __main__ as svc
from app.alerts import events, verify
from app.alerts.social import escolha, ficha, motor, situacoes, texto

UTC = dt.timezone.utc
AGORA = dt.datetime(2026, 12, 3, 8, 30, tzinfo=UTC)
SERIE = "situacao-20261203"
ID1 = f"forecast-avisos.{SERIE}.2026120300.completa.1"


# ------------------------------------------------------------------------- apoio
def _png(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (60, 40), "white").save(path, "PNG")
    return path


@pytest.fixture
def amb(tmp_path, monkeypatch):
    base = tmp_path / "Isoline"
    caixa = base / "caixa"
    caixa.mkdir(parents=True)
    (tmp_path / "alerts").mkdir()
    monkeypatch.setattr(situacoes, "ENTREGUES", tmp_path / "alerts" / "social_entregues.json")
    monkeypatch.setattr(verify, "DAYS_DIR", tmp_path / "alerts" / "verif" / "days")
    monkeypatch.setattr(verify, "WARN_FILE", tmp_path / "alerts" / "verif" / "ipma_warnings.json")
    monkeypatch.setattr(motor, "_avisos", set())
    chamadas, temporarias = [], []

    async def figuras(evs, principal, log, so_tendencia=False):
        chamadas.append({"eventos": [e["id"] for e in evs], "principal": principal["id"],
                         "so_tendencia": so_tendencia})
        d = Path(tempfile.mkdtemp(prefix="isoline-tendencia-", dir=tmp_path))
        temporarias.append(d)
        out = {"tendencia": _png(d / "tendencia.png")}
        if not so_tendencia:
            for e in evs:
                out[f"prob_{e['phen']}"] = _png(tmp_path / "figs" / f"prob_{e['phen']}.png")
            out["sinoptico"] = _png(tmp_path / "figs" / "sinoptico.png")
        return out

    monkeypatch.setattr(ficha, "figuras", figuras)
    logs: list[str] = []
    return SimpleNamespace(tmp=tmp_path, base=base, caixa=caixa, logs=logs, log=logs.append,
                           cfg={"social": {"ativo": True, "caixa": str(caixa)}},
                           figuras=chamadas, temporarias=temporarias)


def _3dez():
    f = fixture()
    return f["evento"], f["ipma_active"]


def _st(evs, oficiais=()) -> dict:
    return {"events": copy.deepcopy(list(evs)), "runs": [],
            "ipma": {"seen": [], "active": list(oficiais)}}


def _passo(amb, st, agora=AGORA, **kw) -> list[str]:
    return asyncio.run(motor.passo(st, amb.cfg, amb.log, agora=agora, **kw))


def _pastas(caixa: Path) -> list[str]:
    return sorted(p.name for p in caixa.iterdir() if p.is_dir() and not p.name.startswith("."))


def _proposta(caixa: Path, nome: str) -> dict:
    return json.loads((caixa / nome / "proposta.json").read_text(encoding="utf-8"))


def _publicadas(amb, serie, entradas) -> None:
    f = amb.base / "publicadas.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except OSError:
        d = {"versao": 1, "series": {}}
    d["series"].setdefault(serie, []).extend(entradas)
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def _publica(amb, pid, quando="2026-12-03T08:41:00Z") -> None:
    """O publicador publicou a proposta ``pid`` que está na caixa."""
    p = _proposta(amb.caixa, pid)
    _publicadas(amb, p["serie"], [{"id": pid, "origem": "forecast-avisos", "quando": quando,
                                  "rede": "instagram", "link": "https://x/",
                                  "registo": p["registo"]}])


def _registo() -> dict:
    return json.loads(situacoes.ENTREGUES.read_text(encoding="utf-8"))


def _dia_verificado(d="2026-12-03", ipma="yellow", obs="") -> None:
    rec = {"day": d, "verified": f"{d}T07:00", "obs": bool(obs), "types": {"Nevoeiro": {"rows": {
        "GDA": {"fc": "vigilancia", "fc_p": 0.86, "ipma": ipma, "ipma_seen": None, "obs": obs,
                "outcome": None, "lead_h": None}}}}}
    verify.DAYS_DIR.mkdir(parents=True, exist_ok=True)
    (verify.DAYS_DIR / f"{d}.json").write_text(json.dumps(rec), encoding="utf-8")


# ------------------------------------------------------------------------- propostas
def test_primeira_entrega(amb):
    ev, of = _3dez()
    ids = _passo(amb, _st([ev], of))
    assert ids == [ID1]
    assert _pastas(amb.caixa) == [ID1]
    p = _proposta(amb.caixa, ID1)
    assert p["serie"] == SERIE and p["renovacao"] is False
    assert p["capa"]["numero"] == "64 %"
    assert p["texto"].startswith("🌫️ Nevoeiro persistente")
    assert {"prob_nevoeiro.png", "tendencia.png", "sinoptico.png"} <= {
        f.name for f in (amb.caixa / ID1).iterdir()}
    reg = _registo()["situacoes"][SERIE]
    assert reg["eventos"] == ["nevoeiro-20261201"] and reg["dias"] == ["2026-12-03"]
    [e] = reg["entregas"]
    assert e["id"] == ID1 and e["forma"] == "completa"
    assert e["valida_ate"] == "2026-12-03T22:30:00Z"
    assert e["resumo"] == escolha.resumo_situacao([ev], of)
    # a pasta temporária da tendência para as redes não fica para trás
    assert amb.temporarias and not any(d.exists() for d in amb.temporarias)
    assert amb.figuras[0]["so_tendencia"] is False


def test_idempotente(amb):
    """Review Focus 1: o serviço reiniciado a meio de uma situação não volta a entregar."""
    ev, of = _3dez()
    assert _passo(amb, _st([ev], of)) == [ID1]
    assert _passo(amb, _st([ev], of)) == []
    assert _passo(amb, _st([ev], of), agora=AGORA + dt.timedelta(minutes=5)) == []
    assert _pastas(amb.caixa) == [ID1]
    assert len(_registo()["situacoes"][SERIE]["entregas"]) == 1


def test_atualizacao_so_com_15_pontos(amb):
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    _publica(amb, ID1)
    ev12 = copy.deepcopy(ev)
    ev12["last_run"] = "2026-12-03T12:00:00"
    ev12["areas"]["GDA"]["p_o"] = 0.74                    # +10 pontos: o público já viu 64 %
    tarde = AGORA + dt.timedelta(hours=12)
    assert _passo(amb, _st([ev12], of), agora=tarde) == []
    ev12["areas"]["GDA"]["p_o"] = 0.80                    # +16 pontos
    ids = _passo(amb, _st([ev12], of), agora=tarde)
    assert ids == [f"forecast-avisos.{SERIE}.2026120312.atualizacao.2"]
    p = _proposta(amb.caixa, ids[0])
    assert p["texto"].startswith("Atualização: ")
    assert p["renovacao"] is False and p["capa"]["numero"] == "80 %"
    assert _passo(amb, _st([ev12], of), agora=tarde) == []


def test_areas_que_trocam_de_lugar_nao_atualizam(amb):
    """I3: as mesmas áreas confirmadas, agora por outra ordem de probabilidade: nada."""
    ev = evento("vento", [dia(7)], {"Guarda": 0.70, "Viseu": 0.66}, "laranja", eid="vento-2")
    ev["last_run"] = "2026-12-05T00:00:00"
    [pid] = _passo(amb, _st([ev]), agora=dt.datetime(2026, 12, 5, 8, 30, tzinfo=UTC))
    _publica(amb, pid, "2026-12-05T09:00:00Z")
    ev2 = copy.deepcopy(ev)
    ev2["last_run"] = "2026-12-05T12:00:00"
    ev2["areas"] = {"VIS": dict(ev["areas"]["VIS"], p_o=0.71),
                    "GDA": dict(ev["areas"]["GDA"], p_o=0.69)}
    assert _passo(amb, _st([ev2]), agora=dt.datetime(2026, 12, 5, 20, 30, tzinfo=UTC)) == []


def _h(d, h):
    return dt.datetime(2026, 12, d, h, 30, tzinfo=UTC)


def test_o_dia_que_passa_nao_e_atualizacao(amb):
    """I2: a run das 12 UTC analisa a partir do dia seguinte; o dia em curso sair dos dias do
    evento não é uma mudança da previsão (sonda_dias)."""
    ev = evento("chuva", [dia(7), dia(8), dia(9)], {"Lisboa": 0.75}, "laranja", eid="chuva-7")
    ev["last_run"] = "2026-12-07T00:00:00"
    [pid] = _passo(amb, _st([ev]), agora=_h(7, 8))
    _publica(amb, pid, "2026-12-07T09:00:00Z")
    e2 = copy.deepcopy(ev)
    e2["days"], e2["last_run"] = [dia(8), dia(9)], "2026-12-07T12:00:00"
    for a in e2["areas"].values():
        a.update(days=[dia(8), dia(9)], conf_days=[dia(8), dia(9)], peak_day=dia(8))
    assert _passo(amb, _st([e2]), agora=_h(7, 20)) == []
    assert _passo(amb, _st([e2]), agora=_h(8, 0)) == []


def test_area_e_pico_de_um_dia_que_passou(amb):
    """I2: Faro confirmado só a 7 (e o número publicado é o de Faro a 7); a 7 às 12 UTC fica
    Lisboa, a 8, com o que já tinha: nada mudou para os dias que vêm."""
    ev = evento("vento", [dia(7), dia(8)], {"Faro": 0.8, "Lisboa": 0.7}, "laranja", eid="v")
    ev["areas"]["FAR"].update(days=[dia(7)], conf_days=[dia(7)], peak_day=dia(7))
    ev["areas"]["LSB"].update(days=[dia(8)], conf_days=[dia(8)], peak_day=dia(8))
    ev["last_run"] = "2026-12-07T00:00:00"
    [pid] = _passo(amb, _st([ev]), agora=_h(7, 8))
    _publica(amb, pid, "2026-12-07T09:00:00Z")
    e2 = copy.deepcopy(ev)
    e2["days"], e2["last_run"] = [dia(8)], "2026-12-07T12:00:00"
    del e2["areas"]["FAR"]
    assert _passo(amb, _st([e2]), agora=_h(7, 20)) == []
    # uma subida a sério continua a contar
    e2["areas"]["LSB"]["p_o"] = 0.97
    [pid] = _passo(amb, _st([e2]), agora=_h(7, 21))
    t = _proposta(amb.caixa, pid)["texto"]
    assert ".atualizacao." in pid
    assert "período previsto" not in t and "Faro" not in t.split("\n\n")[2]


def test_fenomeno_que_termina_nao_saiu(amb):
    """I2: temporal publicado (vento a 7, chuva de 7 a 9); a 8 o vento termina: não é uma
    atualização e, quando houver uma, não diz que o vento «saiu da previsão» (sondas, 3)."""
    v = evento("vento", [dia(7)], {"Faro": 0.80}, "laranja", eid="vento-3")
    c = evento("chuva", [dia(7), dia(8), dia(9)], {"Lisboa": 0.75}, "laranja", eid="chuva-3")
    for e in (v, c):
        e["last_run"] = "2026-12-06T00:00:00"
    [pid] = _passo(amb, _st([v, c]), agora=_h(6, 8))
    _publica(amb, pid, "2026-12-06T09:00:00Z")
    serie = _proposta(amb.caixa, pid)["serie"]
    v2 = dict(copy.deepcopy(v), status="terminado")
    c2 = copy.deepcopy(c)
    c2["days"], c2["last_run"] = [dia(8), dia(9)], "2026-12-08T00:00:00"
    c2["areas"]["LSB"].update(days=[dia(8), dia(9)], conf_days=[dia(8), dia(9)], peak_day=dia(8))
    assert _passo(amb, _st([v2, c2]), agora=_h(8, 8)) == []
    # o evento que terminou continua na série (para a verificação)
    assert _registo()["situacoes"][serie]["eventos"] == ["chuva-3", "vento-3"]
    c2["areas"]["LSB"]["p_o"] = 0.95
    [pid] = _passo(amb, _st([v2, c2]), agora=_h(8, 9))
    t = _proposta(amb.caixa, pid)["texto"]
    assert "a probabilidade em Lisboa passou de 75 % para 95 %" in t
    assert "saiu" not in t and "período previsto" not in t


def test_recusada_nao_volta_sem_mudanca(amb):
    """Sem publicação: o Pedro recusou (ou deixou expirar); o mesmo estado não dá nada novo."""
    ev, of = _3dez()
    assert _passo(amb, _st([ev], of)) == [ID1]
    for horas in (1, 13, 20):
        assert _passo(amb, _st([ev], of), agora=AGORA + dt.timedelta(hours=horas)) == []
    assert _pastas(amb.caixa) == [ID1]


def test_renovacao_5_pontos(amb):
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    ev2 = copy.deepcopy(ev)
    ev2["areas"]["GDA"]["p_o"] = 0.67                     # 3 pontos: nada
    assert _passo(amb, _st([ev2], of)) == []
    ev2["areas"]["GDA"]["p_o"] = 0.70                     # 6 pontos: renovação
    ids = _passo(amb, _st([ev2], of))
    assert ids == [f"forecast-avisos.{SERIE}.2026120300.completa.2"]
    p = _proposta(amb.caixa, ids[0])
    assert p["renovacao"] is True and p["capa"]["numero"] == "70 %"
    assert _passo(amb, _st([ev2], of)) == []
    # uma proposta já expirada não se renova
    ev2["areas"]["GDA"]["p_o"] = 0.76
    assert _passo(amb, _st([ev2], of), agora=AGORA + dt.timedelta(hours=15)) == []


def test_renovacao_so_da_pendente(amb):
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    _publica(amb, ID1)
    ev2 = copy.deepcopy(ev)
    ev2["areas"]["GDA"]["p_o"] = 0.72                     # 8 pontos, mas já foi publicada
    assert _passo(amb, _st([ev2], of)) == []


def test_renovacao_por_ipma(amb):
    ev, of = _3dez()
    assert _passo(amb, _st([ev], [])) == [ID1]
    assert _passo(amb, _st([ev], [])) == []
    ids = _passo(amb, _st([ev], of))                      # o IPMA pôs aviso amarelo
    assert ids == [f"forecast-avisos.{SERIE}.2026120300.completa.2"]
    p = _proposta(amb.caixa, ids[0])
    assert p["renovacao"] is True
    assert "aviso amarelo de nevoeiro" in p["capa"]["nota"]
    assert _passo(amb, _st([ev], of)) == []


def test_atualizacao_pendente_sem_razao_retira(amb):
    """I5: publicado 64 %, atualização pendente a 85 %, agora 66 %: a razão da atualização
    desapareceu (face ao publicado não há mudança); retira-se essa atualização em vez de a
    renovar (sondas, 4). A marca fica nessa entrega, não na série."""
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    _publica(amb, ID1)
    e85 = copy.deepcopy(ev)
    e85["areas"]["GDA"]["p_o"] = 0.85
    [atu] = _passo(amb, _st([e85], of), agora=AGORA + dt.timedelta(hours=1))
    assert ".atualizacao.2" in atu
    e66 = copy.deepcopy(ev)
    e66["areas"]["GDA"]["p_o"] = 0.66
    [r] = _passo(amb, _st([e66], of), agora=AGORA + dt.timedelta(hours=2))
    assert ".retirar." in r
    assert _proposta(amb.caixa, r)["motivo"] == motor.MOTIVO_VOLTOU
    sit = _registo()["situacoes"][SERIE]
    assert sit["entregas"][-1]["id"] == atu and sit["entregas"][-1]["retirada"] is True
    assert sit["retirada"] is False
    assert _passo(amb, _st([e66], of), agora=AGORA + dt.timedelta(hours=3)) == []
    # se a previsão voltar a subir, há outra atualização (a retirada não a bloqueia)
    [atu3] = _passo(amb, _st([e85], of), agora=AGORA + dt.timedelta(hours=4))
    assert ".atualizacao.3" in atu3
    p = _proposta(amb.caixa, atu3)
    assert p["renovacao"] is False and "passou de 64 % para 85 %" in p["texto"]


def test_retirada_de_uma_entrega_nao_impede_a_da_serie(amb):
    """I5: depois de retirar uma atualização sem razão, uma proposta pendente posterior ainda
    se retira quando a série acaba (a marca não é a da série)."""
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    _publica(amb, ID1)
    e85 = copy.deepcopy(ev)
    e85["areas"]["GDA"]["p_o"] = 0.85
    _passo(amb, _st([e85], of), agora=AGORA + dt.timedelta(hours=1))
    [r1] = _passo(amb, _st([ev], of), agora=AGORA + dt.timedelta(hours=2))   # retira
    import shutil
    shutil.rmtree(amb.caixa / r1)   # o publicador já o leu (o nome do pedido é ao segundo)
    _passo(amb, _st([e85], of), agora=AGORA + dt.timedelta(hours=3))         # nova pendente
    fim = copy.deepcopy(e85)
    fim["status"] = "terminado"
    [r] = _passo(amb, _st([fim], of), agora=AGORA + dt.timedelta(hours=4))
    assert ".retirar." in r and _proposta(amb.caixa, r)["motivo"] == motor.MOTIVO_PASSOU


def _publica_com_registo(amb, pid, registo, quando="2026-12-03T08:41:00Z") -> None:
    p = _proposta(amb.caixa, pid)
    _publicadas(amb, p["serie"], [{"id": pid, "origem": "forecast-avisos", "quando": quando,
                                  "registo": registo}])


@pytest.mark.parametrize("registo", [{}, {"principal": "nevoeiro"}, [], ["x"], "x",
                                     {"fenomenos": []}, {"fenomenos": {"nevoeiro": 3}},
                                     {"fenomenos": {"nevoeiro": {"numero": "64 %"}}}])
def test_registo_publicado_inutilizavel_compara_com_a_entrega(amb, registo):
    """I6: um registo publicado sem ``fenomenos`` utilizáveis (ou que nem é um objeto) não faz
    de cada fenómeno um «entrou» nem rebenta a série: compara-se com a entrega publicada."""
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    _publica_com_registo(amb, ID1, registo)
    tarde = AGORA + dt.timedelta(hours=12)
    assert _passo(amb, _st([ev], of), agora=tarde) == []
    assert not any("isoline: situacao" in m for m in amb.logs), amb.logs
    ev2 = copy.deepcopy(ev)
    ev2["areas"]["GDA"]["p_o"] = 0.80
    [pid] = _passo(amb, _st([ev2], of), agora=tarde)
    t = _proposta(amb.caixa, pid)["texto"]
    assert ".atualizacao.2" in pid and "a probabilidade na Guarda passou de 64 % para 80 %" in t
    assert "entrou na previsão" not in t
    # o cancelamento também se compara com a entrega
    [pid] = _passo(amb, _st([_cancelado(ev2)], of), agora=tarde + dt.timedelta(hours=1))
    assert "desceu de 64 % para menos de 20 %" in _proposta(amb.caixa, pid)["texto"]


def test_registo_inutilizavel_sem_entregas_nao_entrega(amb):
    """I6: sem registo utilizável e sem nenhuma entrega na série, não há com que comparar: não
    se entrega nada e o registo do serviço di-lo uma vez."""
    ev, of = _3dez()
    _manual(amb, ev, of)
    d = json.loads((amb.base / "publicadas.json").read_text(encoding="utf-8"))
    d["series"][SERIE][0]["registo"] = {"nota": "publicada à mão"}
    (amb.base / "publicadas.json").write_text(json.dumps(d), encoding="utf-8")
    for h in (0, 1):
        assert _passo(amb, _st([ev], of), agora=AGORA + dt.timedelta(hours=h)) == []
    for h in (2, 3):
        assert _passo(amb, _st([_cancelado(ev)], of), agora=AGORA + dt.timedelta(hours=h)) == []
    assert _pastas(amb.caixa) == []
    avisos = [m for m in amb.logs if "registo" in m and SERIE in m]
    assert len(avisos) == 1, amb.logs


def test_forcar_com_registo_inutil(amb):
    """Uma completa não precisa da referência: com a única publicação registada à mão sem
    ``fenomenos`` e sem entregas, ``proposta`` força na mesma (o automático continua a calar)."""
    ev, of = _3dez()
    _manual(amb, ev, of)
    d = json.loads((amb.base / "publicadas.json").read_text(encoding="utf-8"))
    d["series"][SERIE][0]["registo"] = {"nota": "publicada à mão"}
    (amb.base / "publicadas.json").write_text(json.dumps(d), encoding="utf-8")
    assert _passo(amb, _st([ev], of)) == []
    for forcar in (True, ev["id"]):
        [pid] = _passo(amb, _st([ev], of), forcar=forcar)
        assert ".completa." in pid and _proposta(amb.caixa, pid)["renovacao"] is False


def test_verificacao_ignora_registo_invalido(amb):
    """I6: uma publicação com ``registo`` que não é um objeto não deixa a verificação
    rebentar: sem nenhuma entrada utilizável não se entrega nada, e o registo di-lo uma vez."""
    ev, of = _3dez()
    _manual(amb, ev, of)
    _dia_verificado()
    for registo in (["x"], "x", 3):
        d = json.loads((amb.base / "publicadas.json").read_text(encoding="utf-8"))
        d["series"][SERIE][0]["registo"] = registo
        (amb.base / "publicadas.json").write_text(json.dumps(d), encoding="utf-8")
        manha = dt.datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
        for h in (0, 1):
            assert _passo(amb, _st([_terminado(ev)], of),
                          agora=manha + dt.timedelta(hours=h)) == []
    assert _pastas(amb.caixa) == []
    assert not any("attribute" in m or "Error" in m for m in amb.logs), amb.logs
    assert len([m for m in amb.logs if SERIE in m and "registo" in m]) == 1, amb.logs


def _cancelado(ev):
    ev = copy.deepcopy(ev)
    ev["status"], ev["level"], ev["last_run"] = "cancelado", None, "2026-12-03T12:00:00"
    return ev


def test_retirar_quando_cancela_sem_publicacao(amb):
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    tarde = AGORA + dt.timedelta(hours=4)
    ids = _passo(amb, _st([_cancelado(ev)], of), agora=tarde)
    [r] = ids
    assert r.startswith(f"forecast-avisos.{SERIE}.retirar.")
    assert _proposta(amb.caixa, r) == {"versao": 1, "acao": "retirar", "origem": "forecast-avisos",
                                       "serie": SERIE,
                                       "motivo": "a previsão deixou de mostrar o evento"}
    assert _registo()["situacoes"][SERIE]["retirada"] is True
    assert _passo(amb, _st([_cancelado(ev)], of), agora=tarde) == []
    assert len(_pastas(amb.caixa)) == 2                   # a proposta e o pedido; sem cancelamento


def test_retirar_quando_o_dia_passa(amb):
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    fim = copy.deepcopy(ev)
    fim["status"] = "terminado"
    [r] = _passo(amb, _st([fim], of), agora=AGORA + dt.timedelta(hours=2))
    assert _proposta(amb.caixa, r)["motivo"] == "o dia já passou"


def test_nao_retira_a_expirada_nem_a_publicada(amb):
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    assert _passo(amb, _st([_cancelado(ev)], of), agora=AGORA + dt.timedelta(hours=15)) == []
    assert _pastas(amb.caixa) == [ID1]


def test_cancelamento_com_publicacao(amb):
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    _publica(amb, ID1)
    tarde = AGORA + dt.timedelta(hours=12)
    ids = _passo(amb, _st([_cancelado(ev)], of), agora=tarde)
    assert ids == [f"forecast-avisos.{SERIE}.2026120312.cancelamento.2"]
    p = _proposta(amb.caixa, ids[0])
    assert p["texto"].startswith("A previsão de nevoeiro persistente para quinta-feira, 3 de "
                                 "dezembro, já não mostra o nível laranja.")
    assert p["capa"]["linhas"] and p["capa"]["numero"] is None
    assert [s["figura"] for s in p["slides"]] == ["tendencia.png"]
    # M1: a tendência e o registo dizem o número da run mais recente (abaixo de 20 %), não o
    # último confirmado (64 %), como o texto
    assert p["slides"][0]["alt"] == ("Gráfico da probabilidade na Guarda, previsão a previsão, "
                                     "menos de 20 % na mais recente.")
    assert "desceu de 64 % para menos de 20 %" in p["texto"]
    assert p["registo"]["fenomenos"]["nevoeiro"]["numero"] is None
    assert _registo()["situacoes"][SERIE]["entregas"][-1]["resumo"]["fenomenos"]["nevoeiro"][
        "numero"] is None
    assert amb.figuras[-1]["so_tendencia"] is True
    assert _registo()["situacoes"][SERIE]["cancelamento"] is True
    assert _passo(amb, _st([_cancelado(ev)], of), agora=tarde) == []
    assert not any(n.split(".")[2] == "retirar" for n in _pastas(amb.caixa))


def test_cancelamento_substitui_a_pendente_sem_retirar(amb):
    """Uma atualização pendente e o evento cancelado: segue o cancelamento, que substitui a
    pendente no publicador; um «retirar» no mesmo passo podia apanhar o próprio cancelamento."""
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    _publica(amb, ID1)
    ev2 = copy.deepcopy(ev)
    ev2["areas"]["GDA"]["p_o"] = 0.85
    [atu] = _passo(amb, _st([ev2], of), agora=AGORA + dt.timedelta(hours=1))
    assert ".atualizacao.2" in atu
    ids = _passo(amb, _st([_cancelado(ev2)], of), agora=AGORA + dt.timedelta(hours=2))
    assert [i.split(".")[-2] for i in ids] == ["cancelamento"]
    assert not any(".retirar." in n for n in _pastas(amb.caixa))


def _terminado(ev, verif=True):
    ev = copy.deepcopy(ev)
    ev["status"] = "terminado"
    if verif:     # como o verify o deixa (também o de versões anteriores deste código)
        ev["verif"] = {"t": "2026-12-04T07:05:00", "text": "<b>Verificação</b> …"}
    return ev


def _manual(amb, ev, of):
    """A publicação de 3 dez registada à mão e a série criada à mão (Task 7)."""
    _publicadas(amb, SERIE, [{"id": f"manual.{SERIE}.20261203084100", "origem": "forecast-avisos",
                              "quando": "2026-12-03T08:41:00Z", "rede": "instagram",
                              "link": "https://www.instagram.com/p/DgeuQQkoX19/",
                              "registo": escolha.resumo_situacao([ev], of)}])
    situacoes.guardar({"situacoes": {SERIE: {
        "eventos": [ev["id"]], "dias": ["2026-12-03"], "entregas": [], "cancelamento": False,
        "verificacao": False, "retirada": False}}})


def test_verificacao_por_estado(amb):
    ev, of = _3dez()
    _manual(amb, ev, of)
    manha = dt.datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
    # o evento acabou mas ainda não foi verificado: nada
    assert _passo(amb, _st([_terminado(ev, verif=False)], of), agora=manha) == []
    # verificado (pelo verify de uma versão anterior), mas sem o registo do dia: espera, e o
    # registo do serviço di-lo uma só vez
    assert _passo(amb, _st([_terminado(ev)], of), agora=manha) == []
    assert _passo(amb, _st([_terminado(ev)], of), agora=manha) == []
    assert sum("2026-12-03" in m for m in amb.logs) == 1
    _dia_verificado(ipma="yellow")
    ids = _passo(amb, _st([_terminado(ev)], of), agora=manha)
    assert ids == [f"forecast-avisos.{SERIE}.2026120300.verificacao.1"]
    p = _proposta(amb.caixa, ids[0])
    assert p["capa"]["linhas"] == ["Publicámos: Guarda 64 % · 3 dez, 8h41", "IPMA: aviso amarelo"]
    assert "A 3 de dezembro às 8h41 publicámos 64 % para a Guarda." in p["texto"]
    assert "O IPMA teve aviso amarelo na Guarda, não chegou ao laranja." in p["texto"]
    assert amb.figuras[-1]["so_tendencia"] is True
    assert _registo()["situacoes"][SERIE]["verificacao"] is True
    assert _passo(amb, _st([_terminado(ev)], of), agora=manha + dt.timedelta(hours=1)) == []


def test_verificacao_so_com_publicacao(amb):
    ev, of = _3dez()
    _passo(amb, _st([ev], of))                     # entregue, nunca publicada
    _dia_verificado()
    manha = dt.datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
    assert _passo(amb, _st([_terminado(ev)], of), agora=manha) == []
    assert _pastas(amb.caixa) == [ID1]


def _vento10():
    return evento("vento", [dia(10)], {"Porto": 0.8, "Braga": 0.7}, "laranja")


def test_forcar_evento(amb):
    ev, of = _3dez()
    vento = _vento10()
    st = _st([ev, vento], of)
    assert len(_passo(amb, st)) == 2
    assert _passo(amb, st) == []
    ids = _passo(amb, st, forcar="vento-20261210")
    assert ids == ["forecast-avisos.situacao-20261210.2026121000.completa.2"]
    assert _proposta(amb.caixa, ids[0])["renovacao"] is False
    ids = _passo(amb, st, forcar=True)
    assert sorted(ids) == [f"forecast-avisos.{SERIE}.2026120300.completa.2",
                           "forecast-avisos.situacao-20261210.2026121000.completa.3"]
    assert len(_pastas(amb.caixa)) == 5
    assert _passo(amb, st, forcar="nao-existe-20261201") == []
    assert any("nao-existe-20261201" in m for m in amb.logs)


def test_forcar_evento_terminado_da_verificacao(amb):
    """Task 7: «proposta nevoeiro-20261201 --sem-envio» depois do fim, já com verificação."""
    ev, of = _3dez()
    _manual(amb, ev, of)
    _dia_verificado()
    situacoes.ENTREGUES.write_text(json.dumps({"situacoes": {SERIE: {
        "eventos": [ev["id"]], "dias": ["2026-12-03"], "entregas": [], "cancelamento": False,
        "verificacao": True, "retirada": False}}}), encoding="utf-8")
    antes = situacoes.ENTREGUES.read_text(encoding="utf-8")
    rascunhos = amb.tmp / "rascunhos"
    ids = _passo(amb, _st([_terminado(ev)], of), agora=dt.datetime(2026, 12, 4, 9, tzinfo=UTC),
                 forcar=ev["id"], destino=rascunhos)
    assert ids == [f"forecast-avisos.{SERIE}.2026120300.verificacao.1"]
    assert "publicámos 64 % para a Guarda" in _proposta(rascunhos, ids[0])["texto"]
    assert _pastas(amb.caixa) == []
    assert situacoes.ENTREGUES.read_text(encoding="utf-8") == antes


def test_sem_envio_nao_grava(amb):
    ev, of = _3dez()
    rascunhos = amb.tmp / "alerts" / "social_rascunhos"
    for _ in range(2):          # um rascunho com o mesmo id substitui o anterior
        assert _passo(amb, _st([ev], of), destino=rascunhos) == [ID1]
    assert _pastas(rascunhos) == [ID1]
    assert _pastas(amb.caixa) == []
    assert not situacoes.ENTREGUES.exists()
    assert not any(d.exists() for d in amb.temporarias)


def test_sem_envio_nao_precisa_da_caixa(amb):
    ev, of = _3dez()
    amb.cfg["social"] = {"ativo": False, "caixa": str(amb.tmp / "sem" / "caixa")}
    rascunhos = amb.tmp / "rascunhos"
    assert _passo(amb, _st([ev], of), forcar=ev["id"], destino=rascunhos) == [ID1]


def test_inativo_sem_caixa_regista_uma_vez(amb):
    """Review Focus 2: sem o publicador instalado não há entregas, e o registo di-lo uma vez."""
    ev, of = _3dez()
    amb.cfg["social"]["caixa"] = str(amb.tmp / "nao-instalado" / "caixa")
    for _ in range(3):
        assert motor.ativo(amb.cfg, amb.log) is None
        assert _passo(amb, _st([ev], of)) == []
    assert len([m for m in amb.logs if "caixa" in m]) == 1
    assert not situacoes.ENTREGUES.exists()
    # desligado no config.json: nem uma linha
    amb.logs.clear()
    assert motor.ativo({"social": {"ativo": False, "caixa": str(amb.caixa)}}, amb.log) is None
    assert motor.ativo({}, amb.log) is None
    assert amb.logs == []
    assert motor.ativo(amb.cfg | {"social": {"ativo": True, "caixa": str(amb.caixa)}}) == amb.caixa


def test_ativo_expande_o_til(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "Library" / "Application Support" / "Isoline" / "caixa").mkdir(parents=True)
    cfg = {"social": {"ativo": True, "caixa": events.DEFAULTS["social"]["caixa"]}}
    assert motor.ativo(cfg) == tmp_path / "Library" / "Application Support" / "Isoline" / "caixa"


def test_excecao_nao_sai_do_passo(amb, monkeypatch):
    ev, of = _3dez()
    vento = _vento10()

    def falha(evs, forma, *a, **kw):
        if evs[0]["phen"] == "nevoeiro":
            raise ValueError("texto com 2301 caracteres depois de encurtado")
        return real(evs, forma, *a, **kw)

    real = texto.texto
    monkeypatch.setattr(texto, "texto", falha)
    assert _passo(amb, _st([ev], of)) == []
    assert _passo(amb, _st([ev], of)) == []
    erro = f"isoline: {SERIE}: texto com 2301 caracteres depois de encurtado"
    assert amb.logs.count(erro) == 1               # o mesmo erro a cada ciclo: uma linha
    assert _registo()["situacoes"][SERIE]["entregas"] == []
    assert _passo(amb, _st([ev], of), forcar=True) == []
    assert amb.logs.count(erro) == 2               # pedido à mão: diz-se sempre
    # as outras séries seguem
    ids = _passo(amb, _st([ev, vento], of))
    assert ids == ["forecast-avisos.situacao-20261210.2026121000.completa.1"]


def test_falha_na_ficha_limpa_a_tendencia(amb, monkeypatch):
    ev, of = _3dez()

    def rebenta(*a, **kw):
        raise RuntimeError("sem disco")

    monkeypatch.setattr(ficha, "ficha", rebenta)
    assert _passo(amb, _st([ev], of)) == []
    assert any("sem disco" in m for m in amb.logs)
    assert amb.temporarias and not any(d.exists() for d in amb.temporarias)
    assert _registo()["situacoes"][SERIE]["entregas"] == []


def test_registo_estragado_nao_sai_do_passo(amb, monkeypatch):
    ev, of = _3dez()

    def rebenta():
        raise RuntimeError("registo ilegível")

    monkeypatch.setattr(situacoes, "carregar", rebenta)
    assert _passo(amb, _st([ev], of)) == []
    assert any("registo ilegível" in m for m in amb.logs)


def test_entregas_validas_para_o_publicador(amb):
    """Tudo o que o motor põe na caixa passa o validador do publicador (se estiver instalado)."""
    import sys
    sys.path.insert(0, "/Users/pedrotildes/Projetos/Isoline/publicador")
    validador = pytest.importorskip("publicador.proposta")
    ev, of = _3dez()
    _passo(amb, _st([ev], of))                                         # completa
    _publica(amb, ID1)
    ev2 = copy.deepcopy(ev)
    ev2["areas"]["GDA"]["p_o"] = 0.85
    _passo(amb, _st([ev2], of), agora=AGORA + dt.timedelta(hours=1))   # atualização
    ev3 = copy.deepcopy(ev2)
    ev3["areas"]["GDA"]["p_o"] = 0.91
    _passo(amb, _st([ev3], of), agora=AGORA + dt.timedelta(hours=2))   # renovação
    _passo(amb, _st([_cancelado(ev3)], of), agora=AGORA + dt.timedelta(hours=3))  # cancelamento
    _dia_verificado(ipma="orange", obs="visibilidade < 1 km durante 9 h (Guarda)")
    fim = _terminado(_cancelado(ev3))
    fim["status"] = "cancelado"
    _passo(amb, _st([fim], of), agora=dt.datetime(2026, 12, 4, 9, tzinfo=UTC))  # verificação
    vento = _vento10()
    _passo(amb, _st([vento], of))
    _passo(amb, _st([_cancelado(vento)], of), agora=AGORA + dt.timedelta(hours=1))  # retirar
    pastas = _pastas(amb.caixa)
    formas = [n.split(".")[-2] if ".retirar." not in n else "retirar" for n in pastas]
    assert sorted(formas) == sorted(["completa", "atualizacao", "atualizacao", "cancelamento",
                                     "verificacao", "completa", "retirar"])
    for n in pastas:
        p, motivo = validador.validar(amb.caixa / n)
        assert motivo is None, (n, motivo)


# ------------------------------------------------------------------------- serviço
@pytest.fixture
def servico(amb, monkeypatch):
    """O ciclo do serviço sem rede, sem Telegram e sem o estado verdadeiro."""
    st = _st([fixture()["evento"]], fixture()["ipma_active"])
    monkeypatch.setattr(svc, "LOG_FILE", amb.tmp / "alerts" / "service.log")
    monkeypatch.setattr(svc, "RASCUNHOS", amb.tmp / "alerts" / "social_rascunhos")
    monkeypatch.setattr(svc, "_social_lock", asyncio.Lock())
    monkeypatch.setattr(svc, "_social_task", None)
    monkeypatch.setattr(events, "load_state", lambda: copy.deepcopy(st))
    monkeypatch.setattr(events, "save_state", lambda s: None)
    monkeypatch.setattr(events, "load_config", lambda: copy.deepcopy(amb.cfg))
    monkeypatch.setattr(events, "tick", lambda s, now=None: [])

    async def nada(*a, **kw):
        return None

    for nome in ("ipma_step", "ens_step", "verify_step", "catch_up"):
        monkeypatch.setattr(svc, nome, nada)
    chamadas = []

    async def passo_lento(st, cfg, log, agora=None, forcar=False, destino=None):
        chamadas.append({"st": st, "forcar": forcar, "destino": destino})
        await asyncio.sleep(5)
        chamadas[-1]["acabou"] = True
        return []

    monkeypatch.setattr(motor, "passo", passo_lento)
    return SimpleNamespace(st=st, chamadas=chamadas)


def test_cycle_nao_espera_pelo_social(amb, servico):
    async def corre():
        t = time.monotonic()
        await svc.cycle(send=False)
        dur = time.monotonic() - t
        await asyncio.sleep(0)                   # a tarefa social arranca
        return dur

    assert asyncio.run(corre()) < 1.0
    [c] = servico.chamadas
    assert c["forcar"] is False
    assert c["destino"] == svc.RASCUNHOS          # sem envio: rascunhos, nunca a caixa
    assert c["st"]["events"][0]["id"] == "nevoeiro-20261201"
    assert "heartbeat" in c["st"]                  # a cópia do estado do fim do ciclo
    assert not svc._social_lock.locked()          # a tarefa cancelada solta o cadeado


def test_cycle_salta_se_o_anterior_ainda_corre(amb, servico):
    async def corre():
        await svc.cycle(send=True)
        await asyncio.sleep(0)
        await svc.cycle(send=True)
        await asyncio.sleep(0)

    asyncio.run(corre())
    assert len(servico.chamadas) == 1
    assert servico.chamadas[0]["destino"] is None
    assert any("ainda" in m for m in (amb.tmp / "alerts" / "service.log").read_text().splitlines())


def test_cycle_sem_social_desligado(amb, servico):
    amb.cfg["social"]["ativo"] = False
    asyncio.run(svc.cycle(send=True))
    assert servico.chamadas == [] and svc._social_task is None


def test_cycle_social_que_rebenta_nao_para_o_ciclo(amb, servico, monkeypatch):
    def rebenta(cfg, log=None):
        raise RuntimeError("caixa estranha")

    monkeypatch.setattr(motor, "ativo", rebenta)
    asyncio.run(svc.cycle(send=True))             # não levanta


def test_agora_espera_pelo_social(amb, servico, monkeypatch):
    async def passo_curto(st, cfg, log, agora=None, forcar=False, destino=None):
        await asyncio.sleep(0.2)
        servico.chamadas.append("acabou")
        return []

    monkeypatch.setattr(motor, "passo", passo_curto)
    svc.main(["agora", "--sem-envio"])
    assert servico.chamadas == ["acabou"]


def test_comando_proposta_telegram(amb, servico):
    async def corre():
        r = await svc.proposta_telegram()
        await asyncio.sleep(0)
        return r

    assert asyncio.run(corre()) == "A preparar as propostas da isoline.earth…"
    [c] = servico.chamadas
    assert c["forcar"] is True and c["destino"] is None
    assert "/proposta" in svc.HELP


def test_comando_proposta_telegram_desligado(amb, servico):
    amb.cfg["social"]["ativo"] = False
    r = asyncio.run(svc.proposta_telegram())
    assert "desligada" in r and servico.chamadas == []


def test_comando_proposta_linha(amb, servico, monkeypatch, capsys):
    async def passo(st, cfg, log, agora=None, forcar=False, destino=None):
        servico.chamadas.append({"forcar": forcar, "destino": destino})
        return [ID1]

    monkeypatch.setattr(motor, "passo", passo)
    svc.main(["proposta", "nevoeiro-20261201", "--sem-envio"])
    assert servico.chamadas == [{"forcar": "nevoeiro-20261201", "destino": svc.RASCUNHOS}]
    assert str(svc.RASCUNHOS / ID1) in capsys.readouterr().out
    svc.main(["proposta", "nevoeiro-20261201"])
    assert servico.chamadas[-1] == {"forcar": "nevoeiro-20261201", "destino": None}


def test_comando_proposta_todas_sem_envio(amb, servico, monkeypatch, capsys):
    """I7: «proposta --todas --sem-envio» é o ensaio do que o motor faria no ciclo: sem forçar,
    para os rascunhos, mesmo com a parte social desligada (não toca na caixa nem no registo)."""
    async def passo(st, cfg, log, agora=None, forcar=False, destino=None):
        servico.chamadas.append({"forcar": forcar, "destino": destino})
        return [ID1]

    monkeypatch.setattr(motor, "passo", passo)
    amb.cfg["social"]["ativo"] = False
    svc.main(["proposta", "--todas", "--sem-envio"])
    assert servico.chamadas == [{"forcar": False, "destino": svc.RASCUNHOS}]
    assert str(svc.RASCUNHOS / ID1) in capsys.readouterr().out
    svc.main(["proposta", "--todas"])                    # só como ensaio
    assert len(servico.chamadas) == 1
    assert "--sem-envio" in capsys.readouterr().out
    assert "--todas --sem-envio" in svc.__doc__


def test_ensaio_mostra_o_que_o_motor_faria(amb):
    """I7: o ensaio sem forçar dá o mesmo que o ciclo daria (nada, se nada mudou; a atualização,
    se mudou) e não grava nada em social_entregues.json nem na caixa."""
    ev, of = _3dez()
    _passo(amb, _st([ev], of))
    _publica(amb, ID1)
    antes = situacoes.ENTREGUES.read_text(encoding="utf-8")
    rascunhos = amb.tmp / "rascunhos"
    tarde = AGORA + dt.timedelta(hours=12)
    assert _passo(amb, _st([ev], of), agora=tarde, destino=rascunhos) == []
    ev2 = copy.deepcopy(ev)
    ev2["areas"]["GDA"]["p_o"] = 0.85
    [pid] = _passo(amb, _st([ev2], of), agora=tarde, destino=rascunhos)
    assert ".atualizacao.2" in pid and _pastas(rascunhos) == [pid]
    assert situacoes.ENTREGUES.read_text(encoding="utf-8") == antes
    assert _pastas(amb.caixa) == [ID1]


def test_social_que_nao_acaba_solta_o_cadeado(amb, servico, monkeypatch):
    monkeypatch.setattr(svc, "SOCIAL_TIMEOUT_S", 0.1)

    async def corre():
        await svc.cycle(send=True)
        await asyncio.wait([svc._social_task])
        return svc._social_lock.locked()

    assert asyncio.run(corre()) is False
    assert len(servico.chamadas) == 1 and "acabou" not in servico.chamadas[0]
    assert "interrompidas" in (amb.tmp / "alerts" / "service.log").read_text()
