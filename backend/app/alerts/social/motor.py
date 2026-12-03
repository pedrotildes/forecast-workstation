"""O motor das propostas da isoline.earth.

Depois de cada ciclo do serviço, ``passo`` olha para cada situação (eventos confirmados nos
mesmos dias, ``situacoes.agrupar``), compara-a com o que o publicador já publicou na série
(``publicadas.json``) e com a última entrega (``social_entregues.json``), e entrega na caixa do
publicador, no máximo, uma coisa por série:

- **com eventos confirmados** (``cur`` = o resumo da situação):
  - nada ainda na série: a forma ``completa``;
  - uma mudança que pede nova proposta (15 pontos, nível, áreas, dias, fenómenos) face à
    referência (a última publicação ou, sem ela, a última entrega) **e** face à última entrega:
    ``atualizacao`` (com publicação) ou ``completa`` (sem ela);
  - uma atualização pendente cuja razão desapareceu (face à publicação já não há mudança que
    peça nova proposta): um pedido ``retirar``, marcado nessa entrega;
  - senão, com a última entrega pendente (não publicada, ainda válida) e uma mudança de 5
    pontos, de área principal ou da frase do IPMA: a mesma forma com ``renovacao: true``;
  - as comparações com a referência são só do que ainda vem (``escolha.recortar``): os dias
    que passaram, as áreas e o número de um dia que passou e os fenómenos cujo evento terminou
    não contam como mudança; um registo publicado inutilizável dá lugar à entrega publicada;
- **sem eventos confirmados** (todos ``cancelado`` ou ``terminado``):
  - com publicação e os eventos notificados já verificados (``ev["verif"]``, avaliado pelo
    estado) e os registos dos dias em ``verify.DAYS_DIR``: ``verificacao``;
  - com publicação e todos os eventos cancelados: ``cancelamento``;
  - senão, com a última entrega pendente: um pedido ``retirar``.

Idempotente: cada entrega fica em ``social_entregues.json`` logo a seguir, e o mesmo estado não
volta a dar nada. Corre numa tarefa à parte sobre uma cópia do estado; o que falha numa série
fica no registo do serviço e as outras séries seguem; nada sai de ``passo``.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
from pathlib import Path

from .. import events, isoline_caixa, verify
from . import escolha, ficha, situacoes, texto

ORIGEM = "forecast-avisos"
CAIXA = "~/Library/Application Support/Isoline/caixa"      # por omissão (events.DEFAULTS)
LIMIAR_NOVA = escolha.LIMIAR_NOVA            # 15 pontos: nova proposta
LIMIAR_RENOVACAO = 0.05                      # 5 pontos: renovação da pendente
MOTIVO_CANCELADO = "a previsão deixou de mostrar o evento"
MOTIVO_PASSOU = "o dia já passou"
MOTIVO_VOLTOU = "a previsão voltou ao que já foi publicado"
_PENDENTES = ("completa", "atualizacao")     # as formas que se renovam e se retiram
_FIM = ("cancelado", "terminado")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_UTC = dt.timezone.utc

_avisos: set[str] = set()                    # o que já ficou no registo neste processo


def _uma_vez(log, chave: str, msg: str) -> None:
    if log is not None and chave not in _avisos:
        _avisos.add(chave)
        log(msg)


def _t(s) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=_UTC)


def _iso(t: dt.datetime) -> str:
    return t.astimezone(_UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------------- ligar e desligar
def _caixa(cfg: dict) -> Path:
    soc = cfg.get("social") if isinstance(cfg.get("social"), dict) else {}
    return Path(soc.get("caixa") or CAIXA).expanduser()


def ativo(cfg: dict, log=None) -> Path | None:
    """A caixa do publicador, se ``config.json`` → ``social.ativo`` e ela existir; senão None.
    Ligado mas sem caixa (o publicador não está instalado): diz-o no registo uma vez por
    processo. Nunca levanta."""
    try:
        soc = cfg.get("social")
        if not isinstance(soc, dict) or not soc.get("ativo"):
            return None
        caixa = _caixa(cfg)
        if caixa.is_dir():
            return caixa
    except Exception as e:  # noqa: BLE001 — uma configuração estranha só desliga a parte social
        _uma_vez(log, "config", f"isoline: configuração social inválida ({e}); sem propostas")
        return None
    _uma_vez(log, f"caixa:{caixa}",
             f"isoline: a caixa do publicador não existe ({caixa}); sem propostas até existir")
    return None


# ------------------------------------------------------------------------- passo
async def passo(st: dict, cfg: dict, log, agora: dt.datetime | None = None,
                forcar: str | bool = False, destino: Path | None = None) -> list[str]:
    """Decide e entrega; devolve os ids entregues (os pedidos ``retirar`` pelo nome da pasta).

    - ``forcar=True``: uma proposta completa para cada situação ativa (``/proposta``);
    - ``forcar="<evento>"``: só a situação desse evento — completa se estiver ativa; senão a
      verificação ou o cancelamento, se houver publicação, mesmo que já tenham sido entregues;
    - ``destino``: o diretório de rascunho (``--sem-envio``): entrega-se lá, não é preciso a
      caixa, e não se grava nada em ``social_entregues.json``.
    """
    try:
        agora = agora or dt.datetime.now(_UTC)
        if agora.tzinfo is None:
            agora = agora.replace(tzinfo=_UTC)
        if destino is None:
            caixa = ativo(cfg, log)
            if caixa is None:
                return []
            base = caixa.parent
        else:
            caixa, base = Path(destino), _caixa(cfg).parent
        return await _Motor(st, log, agora, caixa, base, gravar=destino is None).correr(forcar)
    except Exception as e:  # noqa: BLE001 — a parte social nunca chega ao ciclo dos avisos
        log(f"isoline: erro {e.__class__.__name__}: {e}")
        return []


class _Motor:
    def __init__(self, st: dict, log, agora: dt.datetime, caixa: Path, base: Path,
                 gravar: bool):
        self.log, self.agora, self.caixa, self.base, self.gravar = log, agora, caixa, base, gravar
        self.eventos = [e for e in (st.get("events") or []) if isinstance(e, dict) and e.get("id")]
        self.por_id = {e["id"]: e for e in self.eventos}
        self.oficiais = list((st.get("ipma") or {}).get("active") or [])
        self.runs = [r for r in (st.get("runs") or []) if isinstance(r, str)]
        self.terminados = {e["id"] for e in self.eventos if e.get("status") == "terminado"}
        self.registo = situacoes.carregar()
        self.sits: dict = self.registo["situacoes"]
        self._pub: dict[str, list[dict]] = {}

    # ---------------------------------------------------------------- apoio
    def pub(self, serie: str) -> list[dict]:
        if serie not in self._pub:
            self._pub[serie] = [p for p in isoline_caixa.publicadas(serie, self.base) or []
                                if isinstance(p, dict)]
        return self._pub[serie]

    def referencia(self, serie: str, pub: list[dict],
                   entregas: list[dict]) -> tuple[bool, dict | None]:
        """``(ok, ref)``: o registo da última publicação, verificado uma vez
        (``escolha.registo_valido``) e usado tal e qual no texto e na ficha. Sem publicação,
        ``(True, None)``. Um registo inutilizável (uma publicação registada à mão, um formato
        antigo) dá o resumo da entrega que foi publicada ou, sem ela, o da última entrega; sem
        nenhuma, ``(False, None)``: não há com que comparar, e o registo do serviço di-lo uma
        vez."""
        if not pub:
            return True, None
        reg = pub[-1].get("registo")
        if escolha.registo_valido(reg):
            return True, reg
        publicada = next((e for e in entregas if e.get("id") == pub[-1].get("id")), None)
        for e in ([publicada] if publicada else []) + entregas[::-1]:
            if isinstance(e.get("resumo"), dict) and e["resumo"].get("fenomenos"):
                return True, e["resumo"]
        _uma_vez(self.log, f"registo:{serie}",
                 f"isoline: {serie}: o registo da última publicação não tem os fenómenos e não "
                 "há entregas com que comparar; sem propostas nesta série")
        return False, None

    def desde(self, evs: list[dict]) -> str:
        """O primeiro dia (ISO) da run mais recente: os dias antes dele já passaram (a run das 12
        UTC analisa a partir do dia seguinte)."""
        ts = []
        for r in self.runs + [e.get("last_run") for e in evs]:
            try:
                ts.append(dt.datetime.fromisoformat(str(r)).replace(tzinfo=None))
            except ValueError:
                continue
        return events.first_day_of(max(ts)).isoformat() if ts else ""

    def guardar(self) -> None:
        if self.gravar:
            situacoes.guardar(self.registo)

    def pendente(self, ult: dict | None, pub: list[dict]) -> bool:
        """A última entrega ainda pode sair: proposta (não cancelamento nem verificação), não
        publicada e dentro do ``valida_ate``."""
        if not ult or ult.get("forma") not in _PENDENTES or ult.get("retirada"):
            return False
        if ult.get("id") in {p.get("id") for p in pub}:
            return False
        fim = _t(ult.get("valida_ate"))
        return fim is not None and fim > self.agora

    # ---------------------------------------------------------------- todas as séries
    async def correr(self, forcar: str | bool) -> list[str]:
        grupos = situacoes.agrupar(self.eventos, self.sits, self.pub)
        antes = json.dumps(self.sits, sort_keys=True, default=str)
        for serie, ids in grupos.items():
            sit = self.sits.setdefault(serie, {"eventos": [], "dias": [], "entregas": [],
                                               "cancelamento": False, "verificacao": False,
                                               "retirada": False})
            # os eventos que acabaram ficam na série (a verificação é de todos)
            acabados = [i for i in sit.get("eventos") or [] if i not in ids
                        and (self.por_id.get(i) or {}).get("status") in _FIM]
            sit["eventos"] = list(ids) + acabados
            sit["dias"] = sorted({d for i in sit["eventos"]
                                  for d in self.por_id[i].get("days", [])})
        if json.dumps(self.sits, sort_keys=True, default=str) != antes:
            self.guardar()

        evento = forcar if isinstance(forcar, str) else None
        if evento is not None:
            serie = (next((s for s, ids in grupos.items() if evento in ids), None)
                     or next((s for s, v in self.sits.items()
                              if evento in (v.get("eventos") or [])), None))
            if serie is None:
                self.log(f"isoline: {evento}: sem situação (o evento não existe, não está "
                         "confirmado ou nunca foi proposto)")
                return []
            alvo = [serie]
        else:
            alvo = list(grupos) + [s for s in self.sits if s not in grupos]

        out: list[str] = []
        for serie in alvo:
            try:
                if serie in grupos:
                    out += await self.ativa(serie, grupos[serie], forcado=bool(forcar))
                else:
                    out += await self.terminada(serie, forcado=evento is not None)
            except Exception as e:  # noqa: BLE001 — esta série fica de fora; as outras seguem
                msg = f"isoline: {serie}: {e}"
                if forcar:                     # pedido à mão: diz-se sempre
                    self.log(msg)
                else:                          # o mesmo erro a cada 5 min: uma vez basta
                    _uma_vez(self.log, f"erro:{msg}", msg)
        return out

    # ---------------------------------------------------------------- situação ativa
    async def ativa(self, serie: str, ids: list[str], forcado: bool) -> list[str]:
        sit = self.sits[serie]
        evs = [self.por_id[i] for i in ids]
        cur = escolha.resumo_situacao(evs, self.oficiais)
        pub = self.pub(serie)
        entregas = sit.get("entregas") or []
        ult = entregas[-1] if entregas else None
        ok, ref_pub = self.referencia(serie, pub, entregas)
        if not ok and not forcado:
            return []                 # uma completa forçada não precisa da referência
        # o tempo a passar não é uma mudança: compara-se só o que ainda vem (escolha.recortar)
        desde = self.desde(evs)
        cur_r = escolha.recortar(cur, desde)

        def muda(ref: dict, limiar: float) -> list:
            return escolha.mudancas(escolha.recortar(ref, desde, cur, self.terminados), cur_r,
                                    limiar)

        renovacao = False
        if forcado or (not pub and not ult):
            forma = "completa"
        else:
            ref = ref_pub if pub else (ult.get("resumo") or {})
            razao = muda(ref, LIMIAR_NOVA)
            if razao and (ult is None or ult.get("retirada")
                          or muda(ult.get("resumo") or {}, LIMIAR_NOVA)):
                forma = "atualizacao" if pub else "completa"
            elif pub and not razao and self.pendente(ult, pub) \
                    and ult.get("forma") == "atualizacao":
                # face ao publicado já não há razão para a atualização pendente: retira-se
                # (renová-la diria «Atualização» do que o público já viu)
                return self.retirar_entrega(serie, ult)
            elif self.pendente(ult, pub) and escolha.mudancas(ult.get("resumo") or {}, cur,
                                                                LIMIAR_RENOVACAO):
                forma, renovacao = ult["forma"], True
                if forma == "atualizacao" and not pub:     # sem publicação não há a que se referir
                    forma = "completa"
            else:
                return []
        ref_txt = escolha.recortar(ref_pub, desde, cur, self.terminados) if ref_pub else None
        return await self.entregar(serie, evs, forma, cur, ref=ref_txt, renovacao=renovacao)

    # ---------------------------------------------------------------- situação que acabou
    async def terminada(self, serie: str, forcado: bool) -> list[str]:
        sit = self.sits[serie]
        if sit.get("verificacao") and not forcado:
            return []                     # depois da verificação já não há nada a fazer
        evs = [self.por_id[i] for i in (sit.get("eventos") or []) if i in self.por_id]
        if not evs or any(e.get("status") not in _FIM for e in evs):
            if forcado:
                self.log(f"isoline: {serie}: nada a propor (a situação não acabou nem está ativa)")
            return []
        pub = self.pub(serie)
        entregas = sit.get("entregas") or []
        ult = entregas[-1] if entregas else None
        cancelados = all(e.get("status") == "cancelado" for e in evs)
        ok, ref_pub = self.referencia(serie, pub, entregas)
        if not ok:
            return []
        # o registo leva os números da run mais recente (um evento cancelado: nenhum)
        resumo = escolha.na_ultima_run(escolha.resumo_situacao(evs, self.oficiais), evs)
        if pub:
            verif = None
            if texto._entradas(pub) or not any(
                    texto._forma_publicada(p) in ("completa", "atualizacao") for p in pub
                    if isinstance(p, dict)):
                verif = self.verificavel(serie, evs, pub)
            else:
                _uma_vez(self.log, f"verif-registo:{serie}",
                         f"isoline: {serie}: nenhuma publicação com registo utilizável; "
                         "sem verificação nesta série")
            if verif is not None:
                # depois da verificação, um cancelamento por entregar já não faz sentido
                return await self.entregar(serie, evs, "verificacao", resumo, ref=ref_pub,
                                           pub=pub, verif=verif,
                                           marcar=("verificacao",) + (("cancelamento",)
                                                                       if cancelados else ()))
            if cancelados and (forcado or not sit.get("cancelamento")):
                return await self.entregar(serie, evs, "cancelamento", resumo, ref=ref_pub,
                                           marcar=("cancelamento",))
        # Só sem outra entrega neste passo: uma proposta nova da série já substitui a pendente,
        # e um «retirar» lido depois dela no publicador apanhá-la-ia.
        if not forcado and not sit.get("retirada") and self.pendente(ult, pub):
            motivo = MOTIVO_CANCELADO if any(e.get("status") == "cancelado" for e in evs) \
                else MOTIVO_PASSOU
            pasta = isoline_caixa.retirar(ORIGEM, serie, motivo, caixa=self.caixa)
            if self.gravar:
                sit["retirada"] = True
                self.guardar()
            self.log(f"isoline: retirar {serie} ({motivo})")
            return [pasta.name]
        if forcado:
            self.log(f"isoline: {serie}: nada a propor (sem publicação, ou à espera da "
                     "verificação)")
        return []

    def retirar_entrega(self, serie: str, ult: dict) -> list[str]:
        """Pede ao publicador que retire a proposta pendente ``ult`` da série; a marca fica nessa
        entrega (``pendente`` passa a falso), não na série, para que uma proposta posterior
        ainda se possa retirar quando a série acabar."""
        pasta = isoline_caixa.retirar(ORIGEM, serie, MOTIVO_VOLTOU, caixa=self.caixa)
        if self.gravar:
            ult["retirada"] = True
            self.guardar()
        self.log(f"isoline: retirar {serie} ({MOTIVO_VOLTOU})")
        return [pasta.name]

    def verificavel(self, serie: str, evs: list[dict], pub: list[dict]) -> dict | None:
        """``{dia: registo do dia de verify}`` quando a verificação já se pode fazer: os eventos
        notificados já têm ``verif`` e há registo de todos os dias (os dos eventos e os das
        publicações). Senão None; a espera pelos registos fica no registo uma vez."""
        if any(not e.get("verif") for e in evs if e.get("notified")):
            return None
        dias = {d for e in evs for d in e.get("days", [])}
        for p in pub:
            fen = (p.get("registo") or {}).get("fenomenos") if isinstance(p.get("registo"),
                                                                            dict) else None
            for f in (fen.values() if isinstance(fen, dict) else []):
                if isinstance(f, dict):
                    dias |= {d for d in f.get("dias") or [] if isinstance(d, str)}
        verif, faltam = {}, []
        for d in sorted(dias):
            rec = verify._load(verify.DAYS_DIR / f"{d}.json", None)
            if isinstance(rec, dict):
                verif[d] = rec
            else:
                faltam.append(d)
        if faltam or not verif:
            _uma_vez(self.log, f"verif:{serie}",
                     f"isoline: {serie}: a verificação espera pelos registos dos dias "
                     f"{', '.join(faltam) or '(nenhum)'}")
            return None
        return verif

    # ---------------------------------------------------------------- entregar
    async def entregar(self, serie: str, evs: list[dict], forma: str, resumo: dict, *,
                       ref: dict | None = None, renovacao: bool = False,
                       pub: list[dict] | None = None, verif: dict | None = None,
                       marcar: tuple[str, ...] = ()) -> list[str]:
        sit = self.sits[serie]
        entregas = sit.setdefault("entregas", [])
        # o texto primeiro: se não couber (ValueError), não se fazem figuras para nada
        txt = texto.texto(evs, forma, self.oficiais, ref=ref, publicadas=pub, verif=verif)
        linhas = texto.linhas_verificacao(evs, pub, verif) if forma == "verificacao" else None
        rp = resumo["fenomenos"][resumo["principal"]]
        principal = self.por_id.get(rp["evento"]) or evs[0]
        figs = await ficha.figuras(evs, principal, self.log, so_tendencia=forma not in _PENDENTES)
        try:
            proposta, ficheiros = ficha.ficha(
                evs, forma, self.oficiais, figs, txt, resumo, self.agora, renovacao,
                n=len(entregas) + 1, serie=serie, ref=ref, linhas=linhas)
            pid = proposta["id"]
            if not _ID.fullmatch(pid):
                raise ValueError(f"id inválido: {pid!r}")
            if not self.gravar:
                shutil.rmtree(self.caixa / pid, ignore_errors=True)    # o rascunho anterior
            pasta = isoline_caixa.propor(proposta, ficheiros, caixa=self.caixa)
        finally:
            _limpar(figs)
        if self.gravar:
            entregas.append({"id": pid, "quando": _iso(self.agora), "forma": forma,
                             "valida_ate": proposta["valida_ate"], "resumo": resumo})
            for k in marcar:
                sit[k] = True
            self.guardar()
            self.log(f"isoline: entregue {pid}" + (" (renovação)" if renovacao else ""))
        else:
            self.log(f"isoline: rascunho em {pasta}")
        return [pid]


def _limpar(figs: dict[str, Path]) -> None:
    """Apaga a pasta temporária da tendência para as redes (``ficha.figuras``)."""
    p = figs.get("tendencia")
    if p is not None and Path(p).parent.name.startswith("isoline-tendencia-"):
        shutil.rmtree(Path(p).parent, ignore_errors=True)
