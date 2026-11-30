"""API HTTP das receitas (prefixo ``/api/recipes``)."""
from __future__ import annotations

from dataclasses import asdict
from urllib.parse import quote

from fastapi import APIRouter, Body, HTTPException, Query, Response
from fastapi.responses import FileResponse

from . import runner, store
from .data import Ctx, ReceitaErro
from .header import parse_header

router = APIRouter(prefix="/api/recipes")

_NAO_EXISTE = "A receita não existe."


def _path(rid: str):
    try:
        return store.recipe_path(rid)
    except KeyError:
        raise HTTPException(404, _NAO_EXISTE) from None


@router.get("")
def list_recipes(response: Response):
    pasta = store.ensure_folder()
    response.headers["X-Receitas-Pasta"] = quote(str(pasta))
    return [asdict(i) for i in store.list_recipes()]


@router.post("/run")
def run(body: dict = Body(...)):
    rid = body.get("id")
    if not isinstance(rid, str) or not rid:
        raise HTTPException(400, "Falta a receita a correr.")
    path = _path(rid)
    info = parse_header(path.read_text(encoding="utf-8", errors="replace"), path.stem)
    p = body.get("p")
    d = {**body, "p": {**(p if isinstance(p, dict) else {}), "_dados": info.dados}}
    try:
        ctx = Ctx.from_request(d)
    except ReceitaErro as e:
        raise HTTPException(400, str(e)) from None
    try:
        return {"job": runner.start_job(path, ctx.to_json())}
    except runner.Busy:
        raise HTTPException(409, "Já está a correr uma receita.") from None


@router.get("/job/{job}")
def job(job: str):
    try:
        return runner.job_status(job)
    except KeyError:
        raise HTTPException(404, "O trabalho não existe.") from None


@router.post("/job/{job}/stop")
def stop(job: str):
    try:
        return {"ok": runner.stop_job(job)}
    except KeyError:
        raise HTTPException(404, "O trabalho não existe.") from None


def _fig(job: str, n: int, fmt: str, media: str):
    try:
        return FileResponse(runner.figure_path(job, n, fmt), media_type=media)
    except KeyError:
        raise HTTPException(404, "A figura não existe.") from None


@router.get("/job/{job}/fig/{n}.png")
def fig_png(job: str, n: int, dpi: int = Query(150)):
    if dpi not in (150, 300):
        raise HTTPException(400, "dpi tem de ser 150 ou 300.")
    return _fig(job, n, "png300" if dpi == 300 else "png", "image/png")


@router.get("/job/{job}/fig/{n}.pdf")
def fig_pdf(job: str, n: int):
    return _fig(job, n, "pdf", "application/pdf")


# Estas têm de vir antes das rotas ``/{rid}/...``, para não serem apanhadas por elas.
@router.post("/folder/open")
def folder_open():
    store.open_folder()
    return {"ok": True}


@router.post("/restore")
def restore():
    return {"copiados": store.restore_examples()}


@router.post("/{rid}/open")
def open_recipe(rid: str):
    _path(rid)
    store.open_in_editor(rid)
    return {"ok": True}


@router.post("/{rid}/duplicate")
def duplicate(rid: str):
    _path(rid)
    return {"id": store.duplicate(rid)}
