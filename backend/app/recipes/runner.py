"""Corre cada receita num processo filho próprio (``spawn``), uma de cada vez.

O filho regista o módulo ``receita``, corre o ficheiro com ``runpy`` e grava as figuras abertas
(PNG a 150 e 300 dpi e PDF) na pasta do trabalho. Envia ao pai, por um tubo só de ida, a fase
(«A obter dados…», «A correr…»), o texto impresso e, no fim, o número de figuras e o erro.
O pai lê o tubo numa thread por trabalho e mata o filho no limite de tempo ou ao «Parar».

O pai fecha a sua cópia da ponta de escrita logo depois de arrancar o filho: se o filho morrer,
mesmo a meio de uma mensagem, a leitura acaba em ``EOFError``/``OSError`` em vez de ficar presa.
"""
from __future__ import annotations

import io
import multiprocessing as mp
import os
import re
import secrets
import shutil
import sys
import threading
import time
from pathlib import Path

from ..config import CACHE_DIR

JOBS_DIR = CACHE_DIR / "recipes"
MAX_OUT = 200_000                    # caracteres de saída guardados (os últimos)
MAX_AGE = 24 * 3600                  # pastas de trabalhos mais antigas são apagadas
KILL_AFTER = 3.0                     # segundos entre terminate() e kill()
POLL = 0.2

CUT = "[…] (saída anterior cortada)\n"
NO_FIGS = "A receita terminou sem figuras."
CRASH = "A receita terminou de forma inesperada"
FMT = {"png": "fig{n}.png", "png300": "fig{n}_300.png", "pdf": "fig{n}.pdf"}
_ID = re.compile(r"[0-9a-f]{12}")


class Busy(Exception):
    """Já está a correr uma receita."""


class _Job:
    def __init__(self, jid: str, path: Path, outdir: Path, timeout: float):
        self.id, self.path, self.outdir, self.timeout = jid, path, outdir, timeout
        self.t0 = time.monotonic()
        self.t1: float | None = None
        self.estado = "a correr"
        self.fase = "A iniciar…"
        self.figuras = 0
        self._parts: list[str] = []         # saída por juntar (ver ``saida``)
        self._size = 0
        self.erro: dict | None = None
        self.aviso: str | None = None
        self.stop = threading.Event()
        self.proc = None
        self.thread: threading.Thread | None = None

    def add_output(self, s: str) -> None:
        # cada linha impressa chega numa mensagem: juntar só quando se lê (ou quando cresce
        # muito) evita copiar os 200 000 caracteres a cada linha
        self._parts.append(s)
        self._size += len(s)
        if self._size > 2 * MAX_OUT:
            self._join()

    def _join(self) -> str:
        out = "".join(self._parts)
        if len(out) > MAX_OUT:
            out = CUT + out[len(out) - (MAX_OUT - len(CUT)):]
        self._parts, self._size = ([out] if out else []), len(out)
        return out

    @property
    def saida(self) -> str:
        return self._join() if len(self._parts) != 1 else self._parts[0]


_lock = threading.Lock()
_jobs: dict[str, _Job] = {}
_current: str | None = None


# ===================================================================== filho
class _PipeWriter(io.TextIOBase):
    """``stdout``/``stderr`` do filho: junta o texto e envia-o ao pai em blocos.

    Envia logo que chega uma linha completa (ou um bloco grande, ou passados 0,3 s desde o
    último envio): um ``print`` antes de um cálculo demorado aparece já no ecrã e não se perde
    se o professor carregar em «Parar».

    Um ``Connection`` não é seguro entre threads, e a receita (ou uma biblioteca) pode escrever
    de várias threads: todo o envio ao pai passa por :meth:`send`, que serializa com um lock.
    """

    CHUNK = 64 * 1024
    EVERY = 0.3
    encoding = "utf-8"

    def __init__(self, conn):
        self.conn, self.buf, self.last = conn, [], time.monotonic()
        self.size = 0
        self.lock = threading.RLock()

    def send(self, msg) -> None:
        with self.lock:
            self.conn.send(msg)

    def writable(self) -> bool:
        return True

    def write(self, s) -> int:
        s = str(s)
        with self.lock:
            self.buf.append(s)
            self.size += len(s)
            if ("\n" in s or self.size >= self.CHUNK
                    or time.monotonic() - self.last >= self.EVERY):
                self.flush()
        return len(s)

    def flush(self) -> None:
        with self.lock:
            if self.buf:
                text = "".join(self.buf)
                self.buf, self.size = [], 0
                for i in range(0, len(text), self.CHUNK):
                    self.send(("saida", text[i:i + self.CHUNK]))
            self.last = time.monotonic()


def _no_show(*args, **kwargs) -> None:
    """``plt.show`` no filho: as figuras abertas são gravadas no fim da receita."""


def _child(path: str, ctx_json: dict, outdir: str, conn) -> None:
    """Corpo do processo filho (tem de ser importável: o contexto é ``spawn``)."""
    # Antes de qualquer import do matplotlib (que lê MPLCONFIGDIR uma vez): na aplicação
    # empacotada, o runtime hook do PyInstaller já correu no arranque deste processo e pôs
    # aqui uma pasta temporária; trocá-la pela persistente evita refazer a cache de fontes.
    from ..config import mpl_config_dir
    mpl_dir = mpl_config_dir()
    if mpl_dir is not None:
        try:
            mpl_dir.mkdir(parents=True, exist_ok=True)
            os.environ["MPLCONFIGDIR"] = str(mpl_dir)
        except OSError:
            pass                        # fica a pasta temporária: mais lento, mas funciona
    import runpy
    import warnings

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import metpy.cbook

    from . import store
    from .api import install
    from .data import Ctx
    from .errors import blocked_get_test_data, format_error

    metpy.cbook.get_test_data = blocked_get_test_data
    # as receitas da galeria acabam em plt.show(): aqui as figuras são gravadas no fim, por isso
    # mostrar é um «não faz nada» silencioso (sem o aviso do Agg «non-interactive» na saída)
    plt.show = _no_show
    warnings.filterwarnings("ignore", message=".*non-interactive, and thus cannot be shown")
    recipe = Path(path)
    erro, k, receita = None, 0, None
    old_out, old_err = sys.stdout, sys.stderr
    w = _PipeWriter(conn)
    try:
        receita = install(Ctx.from_json(ctx_json), status=lambda s: w.send(("fase", s)))
        try:
            os.chdir(store.recipes_dir())
        except OSError:
            os.chdir(recipe.parent)
        sys.argv = [path]
        sys.stdout = sys.stderr = w
        w.send(("fase", "A correr…"))
        try:
            runpy.run_path(path, run_name="__main__")
        except SystemExit as e:
            if e.code not in (None, 0):
                raise
    except BaseException as e:  # noqa: BLE001 — tudo o que a receita lançar vai para o ecrã
        erro = format_error(e, recipe, getattr(receita, "_datasets", ()))
    finally:
        w.flush()
        sys.stdout, sys.stderr = old_out, old_err
    nums = plt.get_fignums()
    if nums:
        w.send(("fase", "A gravar as figuras…"))
    try:
        for n, num in enumerate(nums, 1):
            fig = plt.figure(num)
            fig.savefig(Path(outdir) / FMT["png"].format(n=n), dpi=150, bbox_inches="tight")
            fig.savefig(Path(outdir) / FMT["png300"].format(n=n), dpi=300, bbox_inches="tight")
            fig.savefig(Path(outdir) / FMT["pdf"].format(n=n), bbox_inches="tight")
            k = n
    except Exception as e:  # noqa: BLE001
        if erro is None:
            erro = format_error(e, recipe)
    w.send(("fim", {"figuras": k, "erro": erro}))
    conn.close()


# ===================================================================== pai
def _kill(proc) -> None:
    if proc.is_alive():
        proc.terminate()
        proc.join(KILL_AFTER)
        if proc.is_alive():
            proc.kill()
    proc.join(KILL_AFTER)


def _crash_error(code) -> dict:
    return {"titulo": CRASH, "linha": None, "coluna": None, "codigo": "", "dica": "",
            "mensagem": f"O processo da receita saiu com o código {code}.", "detalhes": ""}


def _handle(job: _Job, kind: str, val) -> bool:
    """Trata uma mensagem do filho. Devolve True no ``fim``."""
    with _lock:
        if kind == "fase":
            job.fase = str(val)
        elif kind == "saida":
            job.add_output(str(val))
        elif kind == "fim":
            job.figuras = int(val.get("figuras") or 0)
            job.erro = val.get("erro")
            return True
    return False


def _drain(job: _Job, conn, limit: float = 2.0) -> None:
    """Guarda o texto que o filho já enviou e o pai ainda não leu (depois de o matar).

    O filho está morto e o pai não tem a ponta de escrita: o tubo acaba em EOF, por isso o ciclo
    termina sempre; o limite de tempo é só uma segurança. Fases e ``fim`` tardios são ignorados.
    """
    end = time.monotonic() + limit
    try:
        while time.monotonic() < end and conn.poll(0):
            kind, val = conn.recv()
            if kind == "saida":
                with _lock:
                    job.add_output(str(val))
    except Exception:  # noqa: BLE001 — EOF ou mensagem cortada a meio: fica o que já se leu
        pass


def _watch(job: _Job, conn) -> None:
    """Lê o tubo até ao ``fim``, até o filho morrer, ao «Parar» ou ao limite de tempo.

    Só se chama ``recv`` depois de ``poll`` dizer que há dados (ou EOF). Como o pai não tem a
    ponta de escrita, um filho morto acaba sempre em EOF, e nunca se fica preso numa leitura.
    """
    global _current
    proc, deadline = job.proc, job.t0 + job.timeout
    final = None
    try:
        while True:
            if job.stop.is_set():
                final = "parado"
                break
            left = deadline - time.monotonic()
            if left <= 0:
                final = "tempo esgotado"
                break
            try:
                if not conn.poll(min(POLL, left)):
                    if proc.is_alive() or conn.poll(0.5):
                        continue
                    final = "morreu"
                    break
                kind, val = conn.recv()
                if _handle(job, kind, val):
                    final = "fim"
                    break
            except Exception:  # noqa: BLE001
                # EOF/OSError: o filho morreu (talvez a meio de uma mensagem); outro erro
                # (p. ex. UnpicklingError): mensagem corrompida. Nunca é um «parado».
                final = "morreu"
                break
    finally:
        if final != "fim" and job.stop.is_set():
            final = "parado"         # stop_job mata o filho: não é uma morte inesperada
        elif final is None:
            final = "morreu"         # exceção inesperada no próprio watcher
        if final == "fim":
            proc.join(KILL_AFTER)
        _kill(proc)
        if final in ("parado", "tempo esgotado"):
            _drain(job, conn)
        with _lock:
            job.t1 = time.monotonic()
            if final == "fim":
                job.estado = "erro" if job.erro else "terminado"
                if not job.erro and job.figuras == 0:
                    job.aviso = NO_FIGS
            elif final == "morreu":
                job.estado, job.erro = "erro", _crash_error(proc.exitcode)
            elif final == "tempo esgotado":
                job.estado = "tempo esgotado"
            else:
                job.estado = "parado"
            job.fase = {"terminado": "Terminado", "erro": "Erro", "parado": "Parado",
                        "tempo esgotado": "Tempo esgotado"}.get(job.estado, job.estado)
            if _current == job.id:
                _current = None
        conn.close()


def _cleanup_old() -> None:
    """Apaga as pastas de trabalhos com mais de 24 h (chamado com o _lock)."""
    if not JOBS_DIR.is_dir():
        return
    limit = time.time() - MAX_AGE
    for d in JOBS_DIR.iterdir():
        try:
            if d.is_dir() and d.name != _current and d.stat().st_mtime < limit:
                shutil.rmtree(d, ignore_errors=True)
                _jobs.pop(d.name, None)
        except OSError:
            pass


def start_job(path: Path, ctx_json: dict, timeout: float = 300) -> str:
    """Começa a receita ``path`` num processo filho; devolve o id do trabalho."""
    global _current
    with _lock:
        cur = _jobs.get(_current) if _current else None
        if cur is not None and cur.estado == "a correr":
            raise Busy("Já está a correr uma receita.")
        _cleanup_old()
        jid = secrets.token_hex(6)
        outdir = JOBS_DIR / jid
        outdir.mkdir(parents=True)
        real = Path(path).resolve()
        job = _Job(jid, real, outdir, timeout)
        mpc = mp.get_context("spawn")
        recv, send = mpc.Pipe(duplex=False)
        job.proc = mpc.Process(target=_child, args=(str(real), ctx_json, str(outdir), send),
                               name=f"receita-{jid}", daemon=True)
        try:
            job.proc.start()
        except BaseException:
            recv.close()
            raise
        finally:
            send.close()            # só o filho escreve: a morte dele dá EOF ao pai
        _jobs[jid] = job
        _current = jid
        job.thread = threading.Thread(target=_watch, args=(job, recv), name=f"receita-{jid}",
                                      daemon=True)
        job.thread.start()
    return jid


def job_status(job: str) -> dict:
    with _lock:
        j = _jobs[job]
        end = j.t1 if j.t1 is not None else time.monotonic()
        return {"estado": j.estado, "fase": j.fase, "figuras": j.figuras, "saida": j.saida,
                "erro": j.erro, "aviso": j.aviso, "segundos": round(end - j.t0, 2)}


def stop_job(job: str) -> bool:
    """Para o trabalho (espera até 5 s que o processo morra). False se já não corria."""
    with _lock:
        j = _jobs[job]
        if j.estado != "a correr":
            return False
        j.stop.set()
    if j.proc is not None and j.proc.is_alive():
        j.proc.terminate()
    if j.thread is not None:
        j.thread.join(KILL_AFTER)
        if j.thread.is_alive() and j.proc is not None:
            j.proc.kill()
        j.thread.join(2)
    return True


def figure_path(job: str, n: int, fmt: str) -> Path:
    if fmt not in FMT or not _ID.fullmatch(str(job)):
        raise KeyError(fmt if fmt not in FMT else job)
    with _lock:
        j = _jobs[job]
        if j.estado == "a correr" or not 1 <= int(n) <= j.figuras:
            raise KeyError(n)
        p = j.outdir / FMT[fmt].format(n=int(n))
    if not p.is_file():
        raise KeyError(n)
    return p
