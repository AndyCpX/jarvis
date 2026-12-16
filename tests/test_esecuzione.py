"""Test del permesso per sessione: approvazione, limite, scadenza, anteprima, file, registro.

Usa un runner finto per la sandbox: nessun Docker, nessuna rete.
Esecuzione: python tests/test_esecuzione.py
"""
import asyncio
import json
import pathlib
import subprocess
import sys
import tempfile
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hub.dynamic import ApprovalQueue  # noqa: E402
from hub.esecuzione import anteprima, make_esecuzione  # noqa: E402
from hub.sandbox import Sandbox  # noqa: E402


class Orologio:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class RunnerFinto:
    """Simula Docker: legge la cartella montata in -v, crea un file di output."""

    def __init__(self):
        self.chiamate = []
        self.visti = []  # file presenti nella cartella di lavoro al momento dell'esecuzione

    def __call__(self, args, **kwargs):
        self.chiamate.append(args)
        if args[0] == "docker" and args[1] == "run":
            montaggio = args[args.index("-v") + 1]
            cartella = pathlib.Path(montaggio.rsplit(":/work", 1)[0])
            self.visti.append(sorted(f.name for f in cartella.iterdir()))
            (cartella / "risultato.txt").write_text("4", encoding="utf-8")
        return subprocess.CompletedProcess(args, 0, b"4\n", b"")


def _ctx(sid: str):
    return SimpleNamespace(session=SimpleNamespace(id=sid))


def _setup(base: pathlib.Path, limite: int = 3, ttl: float = 1800):
    runner = RunnerFinto()
    coda = ApprovalQueue()
    orologio = Orologio()
    ese = make_esecuzione(
        Sandbox(runner=runner), base / "run", coda,
        input_dir=base / "input", log_path=base / "log" / "esecuzioni.jsonl",
        limite=limite, ttl_s=ttl, clock=orologio)
    return runner, coda, ese, orologio


def _esegui(ese, sid="s1", codice="print(2+2)", descrizione="prova"):
    return asyncio.run(ese.esegui_codice(codice=codice, descrizione=descrizione,
                                         tool_context=_ctx(sid)))


def test_prima_chiamata_va_in_coda_con_anteprima():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese, _ = _setup(pathlib.Path(d))
        res = _esegui(ese, codice="print('visibile')")
        assert res["stato"] == "in_attesa_di_approvazione", res
        assert runner.chiamate == [], "nessuna esecuzione senza approvazione"
        assert "print('visibile')" in res["anteprima"]
        assert coda.summary()[0]["argomenti"]["codice"] == "print('visibile')"


def test_approvazione_esegue_e_concede_il_permesso():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese, _ = _setup(pathlib.Path(d), limite=3)
        pid = _esegui(ese)["id"]
        msg = asyncio.run(coda.approve(pid))
        assert "ok" in msg, msg
        assert len(runner.chiamate) == 1
        assert ese.permessi["s1"]["rimasti"] == 2


def test_permesso_vale_solo_per_la_sessione_che_l_ha_ottenuto():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese, _ = _setup(pathlib.Path(d))
        asyncio.run(coda.approve(_esegui(ese, sid="s1")["id"]))
        assert _esegui(ese, sid="s1")["esito"] == "ok"
        altra = _esegui(ese, sid="s2")
        assert altra["stato"] == "in_attesa_di_approvazione", "la sessione s2 non eredita il permesso"


def test_limite_di_tentativi():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese, _ = _setup(pathlib.Path(d), limite=3)
        asyncio.run(coda.approve(_esegui(ese)["id"]))  # tentativo 1
        assert _esegui(ese)["esito"] == "ok"           # tentativo 2
        assert _esegui(ese)["esito"] == "ok"           # tentativo 3
        assert _esegui(ese)["stato"] == "in_attesa_di_approvazione"
        assert len(runner.chiamate) == 3


def test_permesso_scade_dopo_il_tempo():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese, orologio = _setup(pathlib.Path(d), limite=5, ttl=600)
        asyncio.run(coda.approve(_esegui(ese)["id"]))
        orologio.t = 599
        assert _esegui(ese)["esito"] == "ok"
        orologio.t = 601
        assert _esegui(ese)["stato"] == "in_attesa_di_approvazione"


def test_revoca_vale_per_tutte_le_sessioni():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese, _ = _setup(pathlib.Path(d), limite=5)
        asyncio.run(coda.approve(_esegui(ese, sid="s1")["id"]))
        asyncio.run(coda.approve(_esegui(ese, sid="s2")["id"]))
        assert "revocati" in ese.revoca()
        assert _esegui(ese, sid="s1")["stato"] == "in_attesa_di_approvazione"
        assert "nessun permesso" in ese.revoca()


def test_annulla_non_esegue():
    with tempfile.TemporaryDirectory() as d:
        runner, coda, ese, _ = _setup(pathlib.Path(d))
        pid = _esegui(ese)["id"]
        assert "annullata" in coda.annulla(pid)
        assert "nessuna richiesta" in asyncio.run(coda.approve(pid))
        assert runner.chiamate == []


def test_file_in_ingresso_copiati_e_prodotti_elencati():
    with tempfile.TemporaryDirectory() as d:
        base = pathlib.Path(d)
        (base / "input").mkdir()
        (base / "input" / "vendite.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        runner, coda, ese, _ = _setup(base)
        assert ese.elenca_input() == {"file": ["vendite.csv"]}
        asyncio.run(coda.approve(_esegui(ese)["id"]))
        assert "vendite.csv" in runner.visti[0], "il file in ingresso è nella cartella di lavoro"
        assert (base / "input" / "vendite.csv").exists(), "l'originale non viene toccato"
        res = asyncio.run(ese._esegui("print(1)", "", "s1"))
        assert res["file_prodotti"] == ["risultato.txt"]


def test_ogni_esecuzione_e_registrata():
    with tempfile.TemporaryDirectory() as d:
        base = pathlib.Path(d)
        runner, coda, ese, _ = _setup(base)
        asyncio.run(coda.approve(_esegui(ese, codice="print('log')", descrizione="prova log")["id"]))
        righe = (base / "log" / "esecuzioni.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(righe) == 1
        r = json.loads(righe[0])
        assert r["codice"] == "print('log')" and r["esito"] == "ok" and r["sessione"] == "s1"


def test_anteprima_tronca_il_codice_lungo():
    codice = "\n".join(f"riga {i}" for i in range(30))
    testo = anteprima(codice, righe=15)
    assert "riga 14" in testo and "riga 15" not in testo and "+15 righe" in testo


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
