"""Dados para as receitas: contexto do pedido, leitor só-arquivo, ``campos``/``corte`` (xarray)
e ``sondagem``/``serie`` (pandas).

Na fonte «previsao» os campos vêm do modelo como em qualquer separador (arquivo, cache,
servidores). Na fonte «caso» só se lê o arquivo do evento, através de :class:`ArchiveOnly`,
que nunca chama ``Model.fetch``: um caso corre sempre igual, com ou sem rede.
"""
from __future__ import annotations

import asyncio
import atexit
import datetime as dt
import importlib
import math
import os
from dataclasses import asdict, dataclass, field

import httpx
import numpy as np

from .. import archive, casetime
from ..grib import Field
from ..models import FieldUnavailable, get_model
from ..models.base import Domain
from ..regions import REGIONS

HOOK_ENV = "FORECAST_RECEITAS_MODELO"
UPPER = ("t", "gh", "u", "v", "w", "r", "q")
HUM = {"q": "r", "r": "q"}           # humidade pedida -> a outra, de onde se deriva

LONG = {
    "t": "Temperatura", "gh": "Altura geopotencial", "u": "Componente zonal do vento",
    "v": "Componente meridional do vento", "w": "Velocidade vertical (ómega)",
    "r": "Humidade relativa", "q": "Humidade específica",
    "msl": "Pressão ao nível médio do mar", "sp": "Pressão à superfície",
    "orog": "Orografia do modelo", "t2m": "Temperatura a 2 m", "d2m": "Ponto de orvalho a 2 m",
    "u10": "Componente zonal do vento a 10 m", "v10": "Componente meridional do vento a 10 m",
    "tp": "Precipitação acumulada desde o início da run", "cape": "CAPE (superfície)",
    "mlcape": "CAPE (camada de mistura)", "mucape": "CAPE (parcela mais instável)",
    "cin": "CIN (superfície)", "pwat": "Água precipitável", "tcc": "Nebulosidade total",
    "lcc": "Nebulosidade baixa", "mcc": "Nebulosidade média", "hcc": "Nebulosidade alta",
    "gust": "Rajada a 10 m", "refc": "Refletividade composta",
    "frzl": "Altitude da isotérmica de 0 °C", "tmax": "Temperatura máxima a 2 m",
    "tmin": "Temperatura mínima a 2 m",
    "swh": "Altura significativa das ondas", "wdir": "Direção de onde vêm as ondas",
    "wper": "Período da onda dominante",
}
# unidades canónicas (models/base.py): usadas quando o texto GRIB falta ou não é compatível
CANON = {
    "t": "K", "gh": "gpm", "u": "m s**-1", "v": "m s**-1", "w": "Pa s**-1", "r": "%",
    "q": "kg kg**-1", "msl": "Pa", "sp": "Pa", "orog": "m", "t2m": "K", "d2m": "K",
    "u10": "m s**-1", "v10": "m s**-1", "tp": "mm", "cape": "J kg**-1", "mlcape": "J kg**-1",
    "mucape": "J kg**-1", "cin": "J kg**-1", "pwat": "mm", "tcc": "%", "lcc": "%", "mcc": "%",
    "hcc": "%", "gust": "m s**-1", "refc": "dBZ", "frzl": "m", "tmax": "K", "tmin": "K",
    "swh": "m", "wdir": "degree", "wper": "s",
}
STANDARD = {
    "t": "air_temperature", "gh": "geopotential_height", "u": "eastward_wind",
    "v": "northward_wind", "w": "lagrangian_tendency_of_air_pressure", "r": "relative_humidity",
    "q": "specific_humidity", "msl": "air_pressure_at_mean_sea_level",
    "sp": "surface_air_pressure", "orog": "surface_altitude", "t2m": "air_temperature",
    "d2m": "dew_point_temperature", "u10": "eastward_wind", "v10": "northward_wind",
    "gust": "wind_speed_of_gust", "tcc": "cloud_area_fraction",
}


class ReceitaErro(Exception):
    """Erro explicado ao professor (em português), sem traceback do interior da aplicação."""


# ===================================================================== event loop
# Um só event loop para todas as chamadas de dados do processo (o filho da receita). NÃO usar
# asyncio.run por chamada: os modelos guardam estado asyncio no próprio objeto (o ICON-EU tem um
# asyncio.Semaphore), que fica preso ao primeiro loop em que é disputado; com um loop novo por
# chamada, a segunda chamada de uma receita falhava com «… is bound to a different event loop».
_LOOP: asyncio.AbstractEventLoop | None = None

MSG_LOOP = ("Os dados da receita (receita.campos, corte, sondagem, serie) não podem ser pedidos "
            "dentro de código asyncio (uma função async ou asyncio.run): chame-os no corpo "
            "normal da receita.")


def _close_loop() -> None:
    global _LOOP
    loop, _LOOP = _LOOP, None
    if loop is None or loop.is_closed():
        return
    try:
        loop.run_until_complete(loop.shutdown_asyncgens())
    except Exception:  # noqa: BLE001 — à saída do processo, fechar é o que importa
        pass
    finally:
        loop.close()


def _aio(coro):
    """Corre ``coro`` até ao fim no event loop persistente do processo (síncrono para a receita)."""
    global _LOOP
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        coro.close()
        raise ReceitaErro(MSG_LOOP)
    if _LOOP is None or _LOOP.is_closed():
        _LOOP = asyncio.new_event_loop()
        atexit.register(_close_loop)
    return _LOOP.run_until_complete(coro)


# ===================================================================== contexto
def _parse_hora(s, o_que: str) -> dt.datetime:
    if isinstance(s, dt.datetime):
        return s
    try:
        return dt.datetime.strptime(str(s), "%Y%m%d%H")
    except ValueError:
        try:
            return archive.parse_t(str(s))
        except ValueError:
            raise ReceitaErro(f"{o_que} inválido: «{s}» (use AAAAMMDDHH)") from None


def _ponto(d, o_que: str = "Ponto") -> dict:
    try:
        lat, lon = float(d["lat"]), float(d["lon"])
    except (KeyError, TypeError, ValueError):
        raise ReceitaErro(f"{o_que} inválido: {d!r}") from None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ReceitaErro(f"{o_que} inválido: latitude {lat:g}, longitude {lon:g}")
    return {"lat": lat, "lon": lon, "nome": str(d.get("nome") or "")}


def _nome_ponto(pt: dict) -> str:
    s = f"{pt['lat']:.2f}°N, {pt['lon']:.2f}°E"
    return f"«{pt['nome']}» ({s})" if pt["nome"] else f"({s})"


def _dentro(pt: dict, box) -> bool:
    lo0, lo1, la0, la1 = box
    return lo0 <= pt["lon"] <= lo1 and la0 <= pt["lat"] <= la1


def _base_model(model_id: str):
    """Modelo de base: o gancho ``FORECAST_RECEITAS_MODELO="mod:func"`` (testes) ou get_model."""
    hook = os.environ.get(HOOK_ENV)
    if hook:
        try:
            mod, fn = hook.split(":", 1)
            factory = getattr(importlib.import_module(mod), fn)
        except (ValueError, ImportError, AttributeError):
            raise ReceitaErro(f"{HOOK_ENV} inválido: «{hook}» (use módulo:função)") from None
    else:
        factory = get_model
    try:
        return factory(model_id)
    except KeyError:
        raise ReceitaErro(f"O modelo «{model_id}» não existe.") from None


@dataclass
class Ctx:
    fonte: str                       # "previsao" | "caso"
    modelo: str                      # id do modelo
    run: dt.datetime
    passo: int
    valido: dt.datetime
    evento: dict | None = None       # {id, name, region, start, end}
    ponto: dict | None = None        # {lat, lon, nome}
    linha: dict | None = None        # {a: {lat, lon, nome}, b: {...}}
    regiao: str | None = None        # id em REGIONS
    p: dict = field(default_factory=dict)

    @classmethod
    def from_request(cls, d: dict) -> "Ctx":
        fonte = d.get("fonte") or "previsao"
        if fonte not in ("previsao", "caso"):
            raise ReceitaErro(f"Fonte desconhecida: «{fonte}» (use «previsao» ou «caso»)")
        modelo = str(d.get("modelo") or "")
        m = _base_model(modelo)
        ponto = _ponto(d["ponto"]) if d.get("ponto") else None
        linha = None
        if d.get("linha"):
            ln = d["linha"]
            if not isinstance(ln, dict) or "a" not in ln or "b" not in ln:
                raise ReceitaErro(f"Linha inválida: {ln!r}")
            linha = {"a": _ponto(ln["a"], "Ponto A"), "b": _ponto(ln["b"], "Ponto B")}
        pts = ([ponto] if ponto else []) + ([linha["a"], linha["b"]] if linha else [])
        evento = None
        if fonte == "caso":
            eid = d.get("evento")
            ev = archive.get_event(eid) if eid else None
            if ev is None:
                raise ReceitaErro(f"O evento «{eid or ''}» não existe no arquivo.")
            evento = {k: ev.get(k) for k in ("id", "name", "region", "start", "end")}
            evento["region"] = evento["region"] or "nea"
            regiao = evento["region"]
            if not d.get("instante"):
                raise ReceitaErro("Falta o instante do caso.")
            t = _parse_hora(d["instante"], "Instante")
            run, passo = casetime.run_step_at(modelo, t)
            if passo not in archive.archived_steps(modelo, run):
                raise ReceitaErro(f"O arquivo do evento «{evento['name']}» não tem {m.name} "
                                  f"às {t:%d/%m %H} UTC.")
            ext = REGIONS[regiao].extent
            for pt in pts:
                if not _dentro(pt, ext):
                    raise ReceitaErro(
                        f"O ponto {_nome_ponto(pt)} está fora da região do evento "
                        f"({REGIONS[regiao].name}: {ext[0]:g}…{ext[1]:g}°E, "
                        f"{ext[2]:g}…{ext[3]:g}°N).")
        else:
            run = _parse_hora(d.get("run"), "Run")
            try:
                passo = int(d.get("passo") or 0)
            except (TypeError, ValueError):
                raise ReceitaErro(f"Passo inválido: «{d.get('passo')}»") from None
            regiao = d.get("regiao") or None
            if regiao is not None and regiao not in REGIONS:
                raise ReceitaErro(f"A região «{regiao}» não existe.")
            if regiao and getattr(m, "coverage", None) and not m.covers_box(*REGIONS[regiao].extent):
                raise ReceitaErro(m.outside_msg())
        for pt in pts:
            if not m.covers(pt["lat"], pt["lon"]):
                raise ReceitaErro(m.outside_msg())
        return cls(fonte=fonte, modelo=modelo, run=run, passo=passo,
                   valido=run + dt.timedelta(hours=passo), evento=evento, ponto=ponto,
                   linha=linha, regiao=regiao, p=dict(d.get("p") or {}))

    def to_json(self) -> dict:
        d = asdict(self)
        d["run"], d["valido"] = self.run.isoformat(), self.valido.isoformat()
        return d

    @classmethod
    def from_json(cls, d: dict) -> "Ctx":
        d = dict(d)
        d["run"] = dt.datetime.fromisoformat(d["run"])
        d["valido"] = dt.datetime.fromisoformat(d["valido"])
        return cls(**d)


# ===================================================================== só-arquivo
class ArchiveOnly:
    """Modelo que só lê o arquivo do evento (``archive.load_field``), nunca os servidores.

    Serve ``get_profile``/``fetch_grids``: ``levels`` são os níveis com ``t_<p>.npz`` no
    ``(run, passo)`` do contexto e ``has`` só é verdadeiro se o ficheiro existir."""

    global_download = False

    def __init__(self, model, region_extent: tuple, run: dt.datetime | None = None,
                 step: int | None = None):
        self.base = model
        self.id, self.name = model.id, model.name
        self.resolution = getattr(model, "resolution", "")
        self.source = getattr(model, "source", "")
        self.native = set(getattr(model, "native", set()))
        self.description = getattr(model, "description", "")
        self.region_extent = tuple(region_extent)
        self.coverage = self.region_extent
        self.run, self.step = run, step
        self.levels: list[int] = []
        if run is not None and step is not None:
            self.levels = sorted({p for n, p in self.stored() if n == "t" and p}, reverse=True)

    def _file(self, name: str, level: int = 0):
        return archive._path(self.id, self.run, self.step, (name, level))

    def stored(self) -> list[tuple[str, int]]:
        """Chaves (nome, nível) guardadas no (run, passo) do contexto."""
        if self.run is None:
            return []
        d = self._file("x").parent
        out = []
        for f in sorted(d.glob("*.npz")) if d.exists() else []:
            name, _, lv = f.stem.rpartition("_")
            out.append((name, int(lv)) if name and lv.isdigit() else (f.stem, 0))
        return out

    def has(self, name: str, level: int = 0) -> bool:
        if self.run is None:
            return name in self.native and (not level or level in self.levels)
        if level:
            return self._file(name, level).exists()
        return self._file(name).exists() or any(self._file(name).parent.glob(f"{name}_*.npz"))

    def covers(self, lat: float, lon: float) -> bool:
        lo0, lo1, la0, la1 = self.region_extent
        return lo0 <= lon <= lo1 and la0 <= lat <= la1

    def covers_box(self, lon0, lon1, lat0, lat1) -> bool:
        lo0, lo1, la0, la1 = self.region_extent
        return lon0 < lo1 and lon1 > lo0 and lat0 < la1 and lat1 > la0

    def outside_msg(self) -> str:
        lo0, lo1, la0, la1 = self.region_extent
        return (f"Este local está fora da região do evento ({lo0:g}…{lo1:g}°E, "
                f"{la0:g}…{la1:g}°N): o arquivo só guarda essa região.")

    def last_nominal_step(self, run) -> int:
        return self.base.last_nominal_step(run) if hasattr(self.base, "last_nominal_step") else 0

    async def list_runs(self) -> list[dt.datetime]:
        return archive.archived_runs(self.id)

    async def list_steps(self, run: dt.datetime) -> list[int]:
        return archive.archived_steps(self.id, run)

    async def fetch(self, run, step, keys, domain) -> dict:
        # o quadrado de ponto (Domain.tile, 4° + 1° de margem) pode sair da caixa arquivada
        # perto da borda da região: recorta-se à região do evento, que o arquivo cobre
        domain = _clip(domain, self.region_extent)

        def load():
            return {k: f for k in dict.fromkeys(keys)
                    if (f := archive.load_field(self.id, run, step, k, domain)) is not None}
        return await asyncio.to_thread(load)


def source_model(ctx: Ctx):
    """O modelo real (previsão) ou o leitor só-arquivo (caso)."""
    base = _base_model(ctx.modelo)
    if ctx.fonte != "caso":
        return base
    region = (ctx.evento or {}).get("region") or ctx.regiao or "nea"
    return ArchiveOnly(base, REGIONS[region].extent, run=ctx.run, step=ctx.passo)


# ===================================================================== domínio
def _clip(d: Domain, box) -> Domain:
    if not box:
        return d
    lo0, lo1, la0, la1 = box
    return Domain(max(d.lon0, lo0), min(d.lon1, lo1), max(d.lat0, la0), min(d.lat1, la1))


def domain_for(ctx: Ctx, kind: str) -> Domain:
    """Caixa lon/lat a ler: a região, a caixa em torno da linha ou ±5° em torno do ponto.
    Num caso, recorta-se à região do evento; num modelo regional, ao seu domínio."""
    from ..xsection import line_domain
    cov = getattr(_base_model(ctx.modelo), "coverage", None)
    ev_box = REGIONS[ctx.evento.get("region") or "nea"].extent if ctx.fonte == "caso" else None
    if kind == "regiao":
        if not ctx.regiao:
            raise ReceitaErro("Esta receita usa uma região: escolha uma no formulário.")
        d = Domain(*REGIONS[ctx.regiao].extent)
    elif kind == "linha":
        (la0, lo0), (la1, lo1) = linha_pontos(ctx)
        d = line_domain(la0, lo0, la1, lo1)
    elif kind == "ponto":
        la, lo = ponto_latlon(ctx)
        d = Domain(lo - 5, lo + 5, la - 5, la + 5)
    else:
        raise ReceitaErro(f"Tipo de dados desconhecido: «{kind}» (use região, ponto ou linha)")
    return _clip(_clip(d, ev_box), cov)


def ponto_latlon(ctx: Ctx) -> tuple[float, float]:
    if not ctx.ponto:
        raise ReceitaErro("Esta receita usa um ponto: escolha-o no formulário.")
    return ctx.ponto["lat"], ctx.ponto["lon"]


def linha_pontos(ctx: Ctx) -> tuple[tuple[float, float], tuple[float, float]]:
    if not ctx.linha:
        raise ReceitaErro("Esta receita usa uma linha: marque os pontos A e B no formulário.")
    a, b = ctx.linha["a"], ctx.linha["b"]
    return (a["lat"], a["lon"]), (b["lat"], b["lon"])


# ===================================================================== campos
def _units_for(name: str, raw: str) -> str:
    """Texto de unidades que o pint lê: o GRIB, se compatível com o canónico; senão o canónico."""
    from metpy.units import units
    canon = CANON.get(name)
    for cand in (raw, canon):
        if not cand or not str(cand).strip():
            continue
        try:
            u = units(cand)
            if canon and cand != canon and not u.is_compatible_with(units(canon)):
                continue
        except Exception:  # noqa: BLE001 (texto GRIB que o pint não percebe)
            continue
        return cand
    return "dimensionless"


def _fmt(levels) -> str:
    return ", ".join(f"{p:g}" for p in levels)


def _on_grid(f: Field, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
    """Valores de f na grelha de referência (interpolação bilinear se for diferente)."""
    v = np.asarray(f.values, np.float32)
    if v.shape == (len(lats), len(lons)) and np.allclose(f.lats, lats) and np.allclose(f.lons, lons):
        return v
    from scipy.ndimage import map_coordinates
    fi = (np.asarray(lats) - f.lats[0]) / (f.lats[1] - f.lats[0])
    fj = (np.asarray(lons) - f.lons[0]) / (f.lons[1] - f.lons[0])
    FI, FJ = np.meshgrid(fi, fj, indexing="ij")
    return map_coordinates(np.asarray(v, np.float64), [FI, FJ], order=1, mode="nearest").astype(np.float32)


def _falta_msg(m, ctx: Ctx, n: str, levels: list[int], avail: list[int]) -> str:
    miss = [p for p in levels if p not in avail]
    if ctx.fonte == "caso":
        if not avail:
            return f"O arquivo do evento não guarda «{n}» em altitude neste instante."
        return (f"O arquivo do evento guarda neste instante: {_fmt(avail)} hPa; "
                f"pediu {_fmt(miss)} hPa ({n}).")
    if not avail:
        return f"{m.name} não tem «{n}» em altitude."
    return f"{m.name} tem «{n}» nestes níveis: {_fmt(avail)} hPa; pediu {_fmt(miss)} hPa."


def _guardado(m) -> str:
    keys = m.stored() if isinstance(m, ArchiveOnly) else []
    sfc = sorted({n for n, p in keys if not p})
    up = sorted({n for n, p in keys if p})
    partes = []
    if sfc:
        partes.append("à superfície: " + ", ".join(sfc))
    if up:
        partes.append(f"em altitude: {', '.join(up)} ({_fmt(m.levels)} hPa)")
    return "; ".join(partes) or "nada"


def campos(ctx: Ctx, variaveis: list[str], niveis: list[int] | None = None,
           kind: str | None = None):
    """Campos em grelha como ``xarray.Dataset`` (CRS lat/lon já aplicado, unidades pint)."""
    import xarray as xr

    if kind is None:
        kind = ctx.p.get("_dados") or "regiao"
        if kind == "nenhum":
            raise ReceitaErro("Esta receita declara `Dados: nenhum`; mude o cabeçalho para "
                              "`região`, `ponto` ou `linha`")
    if isinstance(variaveis, str):
        variaveis = [variaveis]
    variaveis = list(dict.fromkeys(variaveis))
    if not variaveis:
        raise ReceitaErro("Indique pelo menos uma variável, por exemplo campos([\"t\"]).")
    m = source_model(ctx)
    caso = ctx.fonte == "caso"

    def avail(n, p):
        if m.has(n, p):
            return True
        return n in HUM and m.has(HUM[n], p) and m.has("t", p)

    up = [n for n in variaveis if n in UPPER]
    sfc = [n for n in variaveis if n not in UPPER]
    for n in sfc:
        if n not in LONG and n not in m.native:
            raise ReceitaErro(f"A variável «{n}» não existe. Nomes possíveis: "
                              f"{', '.join(UPPER)} (altitude); {', '.join(sorted(LONG.keys() - set(UPPER)))} "
                              "(superfície).")
        if not m.has(n):
            if caso:
                raise ReceitaErro(f"O arquivo do evento não guarda «{n}» neste instante. "
                                  f"Guarda {_guardado(m)}.")
            raise ReceitaErro(f"{m.name} não tem a variável «{n}».")

    levels: list[int] = []
    if up:
        if niveis is None:
            levels = list(m.levels)
        else:
            try:
                levels = [int(p) for p in ([niveis] if np.isscalar(niveis) else niveis)]
            except (TypeError, ValueError):
                raise ReceitaErro(f"Níveis inválidos: {niveis!r} (use hPa, ex.: [850, 500])") from None
        levels = sorted(set(levels), reverse=True)
        if not levels:
            raise ReceitaErro("Não há níveis de pressão neste instante." if caso
                              else f"{m.name} não tem níveis de pressão.")
        for n in up:
            if not all(avail(n, p) for p in levels):
                ok = [p for p in sorted(set(m.levels), reverse=True) if avail(n, p)]
                raise ReceitaErro(_falta_msg(m, ctx, n, levels, ok))

    keys: list = [(n, 0) for n in sfc]
    for n in up:
        for p in levels:
            keys += [(n, p)] if m.has(n, p) else [(HUM[n], p), ("t", p)]
    keys = list(dict.fromkeys(keys))

    dom = domain_for(ctx, kind)
    try:
        got = _aio(m.fetch(ctx.run, ctx.passo, keys, dom))
    except FieldUnavailable as e:
        raise ReceitaErro(str(e)) from None
    except (OSError, httpx.HTTPError) as e:
        raise ReceitaErro(f"Não foi possível obter os dados de {m.name}: {e}") from None
    falta = [k for k in keys if k not in got]
    if falta:
        n, p = falta[0]
        onde = f"{n} a {p} hPa" if p else n
        if caso:
            raise ReceitaErro(f"O arquivo do evento não cobre esta área para {onde} "
                              "(está fora da região guardada).")
        raise ReceitaErro(f"{m.name} não devolveu {onde} para esta run/passo.")

    shapes = [got[k].values.shape for k in keys]
    shape = max(set(shapes), key=shapes.count)
    ref = next(got[k] for k in keys if got[k].values.shape == shape)
    lats, lons = np.asarray(ref.lats, np.float64), np.asarray(ref.lons, np.float64)

    def grid(k):
        return _on_grid(got[k], lats, lons)

    def attrs(n, un):
        a = {"units": un, "long_name": LONG.get(n, n)}
        if n in STANDARD:
            a["standard_name"] = STANDARD[n]
        return a

    dvars = {}
    for n in sfc:
        dvars[n] = (("latitude", "longitude"), grid((n, 0)), attrs(n, _units_for(n, got[(n, 0)].units)))
    for n in up:
        cube, un = [], None
        for p in levels:
            if (n, p) in got:
                cube.append(grid((n, p)))
                un = un or _units_for(n, got[(n, p)].units)
                continue
            t, h = grid(("t", p)), grid((HUM[n], p))
            if n == "q":
                from ..dynamics import q_from_rh
                cube.append(q_from_rh(t, h, float(p)).astype(np.float32))
            else:
                from ..products import rh_from_q
                cube.append(rh_from_q(t.astype(np.float64), h, float(p)).astype(np.float32))
        dvars[n] = (("isobaric", "latitude", "longitude"), np.stack(cube),
                    attrs(n, un or CANON[n]))

    coords = {
        "latitude": ("latitude", lats, {"units": "degrees_north", "standard_name": "latitude"}),
        "longitude": ("longitude", lons, {"units": "degrees_east", "standard_name": "longitude"}),
        "time": ((), np.datetime64(ctx.valido, "ns"), {"long_name": "Instante de validade"}),
    }
    if up:
        coords["isobaric"] = ("isobaric", np.asarray(levels, np.float64),
                              {"units": "hPa", "long_name": "Pressão", "positive": "down",
                               "standard_name": "air_pressure"})
    ds = xr.Dataset(dvars, coords=coords,
                    attrs={"modelo": m.name, "fonte_dados": getattr(m, "source", "")})
    return ds.metpy.assign_crs(grid_mapping_name="latitude_longitude")


def corte(ctx: Ctx, variaveis: list[str], pontos: int = 100):
    """Corte vertical A→B (``metpy.interpolate.cross_section``) com ``pontos`` pontos."""
    from metpy.interpolate import cross_section
    a, b = linha_pontos(ctx)
    ds = campos(ctx, variaveis, None, kind="linha")
    return cross_section(ds, a, b, steps=pontos)


# ===================================================================== sondagem
SOND_UNITS = {"pressure": "hPa", "height": "m", "temperature": "degC", "dewpoint": "degC",
              "direction": "degrees", "speed": "knot", "u_wind": "knot", "v_wind": "knot"}


def _com_unidades(df, un: dict):
    """``df.units`` para ``metpy.units.pandas_dataframe_to_unit_arrays``. Atribui-se com
    ``object.__setattr__`` porque ``df.units = {…}`` faz o pandas avisar (UserWarning)."""
    object.__setattr__(df, "units", dict(un))
    return df


def _sondagem_df(prof: dict, origem: str):
    """Perfil ``{p, z, t, td, u, v}`` (hPa, m, °C, °C, kt, kt) → DataFrame de baixo para cima."""
    import metpy.calc as mpcalc
    import pandas as pd
    from metpy.units import units

    a = {k: np.asarray(prof[k], np.float64) for k in ("p", "z", "t", "td", "u", "v")}
    ok = np.isfinite(a["p"])
    a = {k: v[ok] for k, v in a.items()}
    order = np.argsort(-a["p"], kind="stable")
    a = {k: v[order] for k, v in a.items()}
    keep = np.concatenate([[True], np.diff(a["p"]) < 0]) if len(a["p"]) else np.zeros(0, bool)
    a = {k: v[keep] for k, v in a.items()}
    u, v = units.Quantity(a["u"], "knot"), units.Quantity(a["v"], "knot")
    df = pd.DataFrame({
        "pressure": a["p"], "height": a["z"], "temperature": a["t"], "dewpoint": a["td"],
        "direction": mpcalc.wind_direction(u, v).m_as("degree"),
        "speed": mpcalc.wind_speed(u, v).m_as("knot"), "u_wind": a["u"], "v_wind": a["v"],
    }, columns=list(SOND_UNITS))
    df.attrs["origem"] = origem
    return _com_unidades(df, SOND_UNITS)


def _nome_estacao(sid: str) -> str:
    from .. import obs
    s = obs.STATION.get(sid)
    return s[2] if s else sid


def sondagem(ctx: Ctx, observada: bool = False):
    """Sondagem no ponto: do modelo (``get_profile``; num caso, os níveis arquivados) ou, com
    ``observada=True``, a radiossonda mais próxima (até 150 km) no instante de validade."""
    lat, lon = ponto_latlon(ctx)
    if observada:
        from .. import obs
        sid, dist = obs.nearest_station(lat, lon)
        if sid is None:
            perto, d = obs.nearest_station(lat, lon, max_km=math.inf)
            raise ReceitaErro(f"Não há radiossonda a menos de 150 km de {_nome_ponto(ctx.ponto)}: "
                              f"a mais próxima é {_nome_estacao(perto)}, a {d:.0f} km.")
        nome = _nome_estacao(sid)
        try:
            prof = _aio(obs.get_obs(sid, ctx.valido))
        except (OSError, httpx.HTTPError) as e:
            raise ReceitaErro(f"Não foi possível obter a sondagem de {nome}: {e}") from None
        if prof is None:
            dica = (" As radiossondas são lançadas às 00 e às 12 UTC."
                    if ctx.valido.hour % 12 or ctx.valido.minute else "")
            raise ReceitaErro(f"Não há sondagem observada de {nome} (a {dist:.0f} km) às "
                              f"{ctx.valido:%d/%m/%Y %H} UTC.{dica}")
        return _sondagem_df(obs.obs_as_sounding(prof)["profile"], f"Radiossonda {nome}")

    from ..sounding.profile import get_profile
    m = source_model(ctx)
    if not m.levels:
        raise ReceitaErro("O arquivo do evento não guarda níveis de pressão neste instante: "
                          "não há sondagem do modelo." if ctx.fonte == "caso"
                          else f"{m.name} não tem níveis de pressão.")
    try:
        s = _aio(get_profile(m, ctx.run, ctx.passo, lat, lon))
    except FieldUnavailable as e:
        raise ReceitaErro(str(e)) from None
    except (OSError, httpx.HTTPError) as e:
        raise ReceitaErro(f"Não foi possível obter os dados de {m.name}: {e}") from None
    return _sondagem_df(s["profile"], m.name)


# ===================================================================== série
def _col(k) -> str:
    """Nome da coluna como em ``series.point_series``: ``t2m``, ``t850``, ``gh500``."""
    return k[0] if not k[1] else f"{k[0]}{k[1]}"


def serie(ctx: Ctx, variaveis: list[str] | None = None, horas: int = 120):
    """Série temporal no ponto (``DataFrame`` indexado por ``valido``, UTC sem fuso).

    Previsão: os passos ``series_steps`` da run, desde o passo 0, até ``horas``. Caso: a cadeia
    de análises arquivadas (``cases.analysis_times``), cada instante lido só do arquivo; o que
    falta fica NaN e ``horas`` é ignorado. As colunas são as mesmas nas duas fontes."""
    import pandas as pd

    from ..series import SURFACE, UPPER_COMMON, series_steps

    lat, lon = ponto_latlon(ctx)
    base = _base_model(ctx.modelo)
    caso = ctx.fonte == "caso"
    keys = [(n, 0) for n in SURFACE if n != "orog" and base.has(n)]
    keys += [k for k in UPPER_COMMON if base.has(*k)]
    cols = [_col(k) for k in keys]
    if variaveis is not None:
        if isinstance(variaveis, str):
            variaveis = [variaveis]
        variaveis = list(dict.fromkeys(variaveis))
        if not variaveis:
            raise ReceitaErro("Indique pelo menos uma variável, por exemplo serie([\"t2m\"]).")
        for n in variaveis:
            if n not in cols:
                raise ReceitaErro(f"A série de {base.name} não tem «{n}». "
                                  f"Colunas possíveis: {', '.join(cols)}.")
        keys = [keys[cols.index(n)] for n in variaveis]
        cols = list(variaveis)
    dom = Domain.tile(lat, lon)

    async def go():
        if caso:
            from ..cases import analysis_times
            ext = source_model(ctx).region_extent
            jobs = []
            for t in analysis_times(base, ctx.evento):
                run, step = casetime.run_step_at(ctx.modelo, t)
                jobs.append((t, ArchiveOnly(base, ext, run=run, step=step), run, step))
        else:
            steps = series_steps(base, await base.list_steps(ctx.run), horas)
            jobs = [(ctx.run + dt.timedelta(hours=s), base, ctx.run, s) for s in steps]
        sem = asyncio.Semaphore(4)

        async def one(m, run, step):
            ks = [k for k in keys if m.has(*k)] if caso else keys
            if not ks:
                return {}
            async with sem:
                try:
                    return await m.fetch(run, step, ks, dom)
                except FieldUnavailable:
                    return {}

        return jobs, await asyncio.gather(*(one(m, r, s) for _, m, r, s in jobs))

    try:
        jobs, got = _aio(go())
    except FieldUnavailable as e:
        raise ReceitaErro(str(e)) from None
    except (OSError, httpx.HTTPError) as e:
        raise ReceitaErro(f"Não foi possível obter os dados de {base.name}: {e}") from None
    if not jobs:
        raise ReceitaErro("O evento não tem instantes de análise." if caso else
                          f"{base.name}: sem passos disponíveis para a run {ctx.run:%Y%m%d%H}.")

    raw: dict = {}
    vals = {c: np.full(len(jobs), np.nan) for c in cols}
    for i, f in enumerate(got):
        for k, c in zip(keys, cols):
            if k in f:
                vals[c][i] = f[k].at(lat, lon)
                raw.setdefault(k, f[k].units)
    idx = pd.DatetimeIndex([t for t, *_ in jobs], name="valido")
    df = pd.DataFrame(vals, index=idx, columns=cols)
    df.attrs["origem"] = base.name
    return _com_unidades(df, {c: _units_for(k[0], raw.get(k, "")) for k, c in zip(keys, cols)})
