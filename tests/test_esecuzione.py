"""Test del permesso di esecuzione di sessione: approvazione una volta, poi tentativi limitati.

Usa un runner finto per la sandbox: nessun Docker, nessuna rete.
Esecuzione: python tests/test_esecuzione.py
"""
import asyncio
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hub.dynamic import ApprovalQueue  # noqa: E402
from hub.esecuzione import make_esecuzione  # noqa: E402
from hub.sandbox import Sandbox  # noqa: E402


class RunnerFinto:
    def __init__(self):
        self.chiamate = []

    def __call__(self, args, **kwargs):
        self.chiamate.append(args)
        return subprocess.CompletedProcess(args, 0, b"4\n", b"")


def _setup(base: pathlib.Path, limite: int = 3):
    runner = RunnerFinto()
    coda = ApprovalQueue()
    ese = make_esecuzione(Sandbox(runner=runner), base, coda, limite=limite)
    return runner, coda, ese


def _esegui(ese, codice="print(2+2)"):
    return asyncio.run(ese.esegui_codice(codice=codice, descrizione="prova"))


def test_prima_chiamata_va_in_coda():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese = _setup(pathlib.Path(d))
        res = _esegui(ese)
        assert res["stato"] == "in_attesa_di_approvazione", res
        assert runner.chiamate == [], "nessuna esecuzione senza approvazione"
        assert len(coda.pending) == 1


def test_codice_visibile_in_pendenti():
    with tempfile.TemporaryDirectory() as d:
        _, coda, ese = _setup(pathlib.Path(d))
        _esegui(ese, codice="print('visibile')")
        assert coda.summary()[0]["argomenti"]["codice"] == "print('visibile')"


def test_approvazione_concede_il_permesso_e_il_limite():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese = _setup(pathlib.Path(d), limite=3)
        pid = _esegui(ese)["id"]
        msg = asyncio.run(coda.approve(pid))
        assert "ok" in msg and "4" in msg, msg
        assert len(runner.chiamate) == 1
        assert ese.tentativi_rimasti == 2, "dopo la prima esecuzione restano 2 tentativi"


def test_tentativi_successivi_senza_coda_fino_al_limite():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese = _setup(pathlib.Path(d), limite=3)
        asyncio.run(coda.approve(_esegui(ese)["id"]))          # approvazione: tentativo 1
        r2 = _esegui(ese)                                       # tentativo 2, senza coda
        r3 = _esegui(ese)                                       # tentativo 3, senza coda
        assert r2["esito"] == "ok" and r3["esito"] == "ok"
        assert len(runner.chiamate) == 3
        assert coda.pending == {}, "con il permesso attivo nulla finisce in coda"
        r4 = _esegui(ese)                                       # limite esaurito
        assert r4["stato"] == "in_attesa_di_approvazione", r4
        assert len(runner.chiamate) == 3, "oltre il limite non si esegue"


def test_revoca_riporta_in_coda():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese = _setup(pathlib.Path(d), limite=5)
        asyncio.run(coda.approve(_esegui(ese)["id"]))
        assert "revocato" in ese.revoca()
        assert _esegui(ese)["stato"] == "in_attesa_di_approvazione"
        assert len(runner.chiamate) == 1
        assert "nessun permesso" in ese.revoca()


def test_annulla_richiesta_non_esegue():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese = _setup(pathlib.Path(d))
        pid = _esegui(ese)["id"]
        assert "annullata" in coda.annulla(pid)
        assert "nessuna richiesta" in asyncio.run(coda.approve(pid))
        assert runner.chiamate == []


def test_id_sconosciuto():
    coda = ApprovalQueue()
    assert "nessuna richiesta" in asyncio.run(coda.approve("nope"))
    assert "nessuna richiesta" in coda.annulla("nope")


if __name__ == "__main__":
    prove = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for p in prove:
        p()
        print(f"ok  {p.__name__}")
    print(f"PASS: {len(prove)} prove")
