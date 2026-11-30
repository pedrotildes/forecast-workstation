import os
import time

import pytest

from app.recipes import runner
from test_recipes_data import ctx, fake_env  # noqa: F401


@pytest.fixture
def env(tmp_path, monkeypatch, fake_env):  # noqa: F811
    rec = tmp_path / "receitas"
    rec.mkdir()
    monkeypatch.setenv("FORECAST_RECEITAS", str(rec))
    monkeypatch.setattr(runner, "JOBS_DIR", tmp_path / "jobs")
    yield rec
    for j in list(runner._jobs):
        runner.stop_job(j)
    runner._jobs.clear()


def recipe(rec, src, name="r"):
    f = rec / f"{name}.py"
    f.write_text(src, encoding="utf-8")
    return f


def ctx_json(**kw):
    return ctx(**kw).to_json()


def wait(job, s=60):
    end = time.monotonic() + s
    while time.monotonic() < end:
        st = runner.job_status(job)
        if st["estado"] != "a correr":
            return st
        time.sleep(0.1)
    runner.stop_job(job)
    raise AssertionError(f"o trabalho {job} não terminou em {s} s")


def test_minimal_recipe_one_png_and_output(env):
    src = ("import matplotlib.pyplot as plt\nimport receita\nprint('olá', receita.p['n'])\n"
           "plt.plot([1,2])\n")
    job = runner.start_job(recipe(env, src), ctx_json(p={"n": 3}))
    assert len(job) == 12 and int(job, 16) >= 0
    st = wait(job)
    assert st["estado"] == "terminado" and st["figuras"] == 1 and "olá 3" in st["saida"]
    assert st["erro"] is None and st["aviso"] is None and st["segundos"] > 0
    assert runner.figure_path(job, 1, "png").read_bytes()[:4] == b"\x89PNG"
    assert runner.figure_path(job, 1, "png300").read_bytes()[:4] == b"\x89PNG"
    assert runner.figure_path(job, 1, "pdf").read_bytes()[:4] == b"%PDF"
    with pytest.raises(KeyError):
        runner.figure_path(job, 2, "png")
    with pytest.raises(KeyError):
        runner.figure_path(job, 1, "svg")
    with pytest.raises(KeyError):
        runner.figure_path("../../etc", 1, "png")
    with pytest.raises(KeyError):
        runner.job_status("000000000000")


def test_main_guard_and_show(env):
    src = ("import matplotlib.pyplot as plt\n"
           "def main():\n    plt.plot([1, 3])\n    plt.show()\n\n"
           "if __name__ == '__main__':\n    main()\n")
    assert wait(runner.start_job(recipe(env, src), ctx_json()))["figuras"] == 1


def test_receita_data_in_child(env):
    src = ("import matplotlib.pyplot as plt\nimport receita\n"
           "ds = receita.campos(['t'], [500])\n"
           "t = ds['t'].sel(isobaric=500)\n"
           "fig, ax = plt.subplots()\n"
           "ax.pcolormesh(ds['longitude'], ds['latitude'], t)\n"
           "ax.set_title(receita.subtitulo())\n")
    st = wait(runner.start_job(recipe(env, src), ctx_json()))
    assert st["estado"] == "terminado", st["erro"]
    assert st["figuras"] == 1


def test_error_reported(env):
    st = wait(runner.start_job(recipe(env, "x = 1\ny = 1 / 0\n"), ctx_json()))
    assert st["estado"] == "erro" and st["erro"]["linha"] == 2
    assert "ZeroDivisionError" in st["erro"]["titulo"] and st["erro"]["codigo"] == "y = 1 / 0"
    assert st["fase"] != "A correr…"
    # erro dentro de uma biblioteca: a linha reportada continua a ser a da receita
    src = "import numpy as np\nnp.reshape(np.arange(3), (2, 2))\n"
    st = wait(runner.start_job(recipe(env, src, "lib"), ctx_json()))
    assert st["estado"] == "erro" and st["erro"]["linha"] == 2
    assert "np.reshape" in st["erro"]["codigo"] and "ValueError" in st["erro"]["titulo"]


def test_syntax_error_reported(env):
    st = wait(runner.start_job(recipe(env, "x = 1\ny = (\n"), ctx_json()))
    assert st["estado"] == "erro" and st["erro"]["titulo"].startswith("Erro de sintaxe")


def test_get_test_data_blocked(env):
    src = "from metpy.cbook import get_test_data\nget_test_data('x.nc')\n"
    st = wait(runner.start_job(recipe(env, src), ctx_json()))
    assert st["estado"] == "erro" and "dados de teste do MetPy" in st["erro"]["mensagem"]


def test_cwd_is_recipes_folder(env):
    src = "import os\nprint(os.getcwd())\n"
    st = wait(runner.start_job(recipe(env, src), ctx_json()))
    assert os.path.realpath(st["saida"].strip()) == os.path.realpath(env)


def test_timeout_kills(env):
    f = recipe(env, "while True:\n    pass\n")
    t0 = time.monotonic()
    st = wait(runner.start_job(f, ctx_json(), timeout=2))
    assert st["estado"] == "tempo esgotado"
    assert time.monotonic() - t0 < 15


def test_stop(env):
    j = runner.start_job(recipe(env, "import time\ntime.sleep(60)\n"), ctx_json())
    time.sleep(0.5)
    t0 = time.monotonic()
    assert runner.stop_job(j) is True
    st = wait(j, 5)
    assert st["estado"] == "parado" and time.monotonic() - t0 < 5
    assert runner.stop_job(j) is False


def test_one_job_at_a_time(env):
    slow = recipe(env, "import time\ntime.sleep(60)\n")
    c = ctx_json()
    j = runner.start_job(slow, c)
    with pytest.raises(runner.Busy):
        runner.start_job(slow, c)
    runner.stop_job(j)
    # depois de parar, pode correr outra logo a seguir
    j2 = runner.start_job(recipe(env, "print(1)\n", "rapida"), c)
    assert wait(j2)["estado"] == "terminado"


def test_child_dies_without_fim(env):
    st = wait(runner.start_job(recipe(env, "import os\nos._exit(3)\n"), ctx_json()))
    assert st["estado"] == "erro"
    assert st["erro"]["titulo"] == "A receita terminou de forma inesperada"


@pytest.mark.parametrize("d", ["0.001", "0.03"])
def test_child_dies_mid_write(env, d):
    # o filho morre a meio de enviar um bloco grande: o pai não pode ficar preso na leitura
    src = f"import os, time\nprint('x' * 20_000_000)\ntime.sleep({d})\nos._exit(1)\n"
    st = wait(runner.start_job(recipe(env, src), ctx_json(), timeout=10), 30)
    assert st["estado"] == "erro"
    assert st["erro"]["titulo"] == "A receita terminou de forma inesperada"
    assert wait(runner.start_job(recipe(env, "print(1)\n", "depois"), ctx_json()))["estado"] \
        == "terminado"


def test_print_from_threads(env):
    # várias threads a escrever ao mesmo tempo no stdout/stderr partilhado do filho
    src = ("import sys, threading\n"
           "def f(c, s):\n"
           "    for _ in range(60):\n"
           "        print(c * 70_000, file=s)\n"
           "ts = [threading.Thread(target=f, args=(c, s))\n"
           "      for c, s in (('a', sys.stdout), ('b', sys.stdout), ('c', sys.stderr))]\n"
           "for t in ts: t.start()\n"
           "for _ in range(60): print('m' * 70_000)\n"
           "for t in ts: t.join()\n"
           "print('fios ok')\n")
    st = wait(runner.start_job(recipe(env, src), ctx_json()), 120)
    assert st["estado"] == "terminado", st["erro"]
    assert st["saida"].rstrip().endswith("fios ok")


class _FakeProc:
    exitcode = None

    def __init__(self):
        self.alive = True

    def is_alive(self):
        return self.alive

    def terminate(self):
        self.alive, self.exitcode = False, -15

    kill = terminate

    def join(self, t=None):
        pass


def test_corrupt_message_is_error_not_stopped(tmp_path):
    import multiprocessing as mp
    recv, send = mp.Pipe(duplex=False)
    job = runner._Job("cccccccccccc", tmp_path / "r.py", tmp_path, timeout=5)
    job.proc = _FakeProc()
    send.send_bytes(b"\x00 isto nao e um pickle")
    t0 = time.monotonic()
    runner._watch(job, recv)
    send.close()
    assert job.estado == "erro" and job.erro["titulo"] == "A receita terminou de forma inesperada"
    assert time.monotonic() - t0 < 5 and not job.proc.alive


def test_many_figures_and_long_output(env):
    src = ("import matplotlib.pyplot as plt\n"
           "for i in range(20):\n    plt.figure()\n    plt.plot([0, i])\n"
           "print('x' * 1_000_000)\nprint('fim da saída')\n")
    job = runner.start_job(recipe(env, src), ctx_json())
    st = wait(job, 120)
    assert st["figuras"] == 20 and len(st["saida"]) <= 200_000
    assert st["saida"].rstrip().endswith("fim da saída")
    assert runner.figure_path(job, 20, "pdf").read_bytes()[:4] == b"%PDF"


def test_no_figures_warning(env):
    st = wait(runner.start_job(recipe(env, "print('só texto')\n"), ctx_json()))
    assert st["estado"] == "terminado" and st["figuras"] == 0
    assert st["aviso"] == "A receita terminou sem figuras."


def test_old_job_dirs_cleaned(env):
    old = runner.JOBS_DIR / "aaaaaaaaaaaa"
    old.mkdir(parents=True)
    (old / "fig1.png").write_bytes(b"x")
    past = time.time() - 25 * 3600
    os.utime(old, (past, past))
    recent = runner.JOBS_DIR / "bbbbbbbbbbbb"
    recent.mkdir()
    j = runner.start_job(recipe(env, "print(1)\n"), ctx_json())
    assert not old.exists() and recent.exists()
    wait(j)
