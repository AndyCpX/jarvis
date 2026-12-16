"""Test della sandbox.

Offline (sempre): comando generato, timeout, troncamento, esito con runner finto.
Integrazione (solo se Docker è attivo e l'immagine è presente): esecuzione reale.

Esecuzione: python tests/test_sandbox.py
"""
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hub import sandbox  # noqa: E402


class RunnerFinto:
    """Sostituisce subprocess.run: registra i comandi e restituisce un risultato predefinito."""

    def __init__(self, stdout=b"", stderr=b"", returncode=0, scade=False):
        self.chiamate = []
        self.stdout, self.stderr, self.returncode, self.scade = stdout, stderr, returncode, scade

    def __call__(self, args, **kwargs):
        self.chiamate.append(args)
        if self.scade and args[:2] == ["docker", "run"]:
            raise subprocess.TimeoutExpired(args, kwargs.get("timeout"))
        return subprocess.CompletedProcess(args, self.returncode, self.stdout, self.stderr)


def test_comando_isolato():
    cmd = sandbox.costruisci_comando(pathlib.Path("C:/tmp/lavoro"), "jarvis-sbx-test")
    assert cmd[:2] == ["docker", "run"]
    assert cmd[cmd.index("--network") + 1] == "none"
    assert "--read-only" in cmd
    assert cmd[cmd.index("--memory") + 1] == "256m"
    assert cmd[cmd.index("--cpus") + 1] == "1"
    assert cmd[cmd.index("--pids-limit") + 1] == "64"
    assert "ALL" in cmd and "no-new-privileges" in cmd
    assert cmd[cmd.index("--name") + 1] == "jarvis-sbx-test"
    # nessuna variabile d'ambiente dell'host
    assert not any(a in ("-e", "--env", "--env-file") for a in cmd)
    assert not any(a.startswith(("-e", "--env")) for a in cmd)
    # una sola cartella montata, e l'immagine è quella fissata
    assert [cmd[i + 1] for i, a in enumerate(cmd) if a == "-v"] == [
        f"{pathlib.Path('C:/tmp/lavoro').resolve()}:/work:rw"]
    assert sandbox.IMMAGINE in cmd
    assert cmd[-3:] == ["python", "-I", "main.py"]


def test_output_ok():
    with tempfile.TemporaryDirectory() as d:
        run = RunnerFinto(stdout=b"4\n", returncode=0)
        r = sandbox.Sandbox(runner=run).esegui(pathlib.Path(d), "print(2+2)")
        assert r["esito"] == "ok" and r["output"] == "4\n" and not r["troncato"]
        assert (pathlib.Path(d) / "main.py").read_text(encoding="utf-8") == "print(2+2)"


def test_errore_di_esecuzione():
    with tempfile.TemporaryDirectory() as d:
        run = RunnerFinto(stderr=b"Traceback...", returncode=1)
        r = sandbox.Sandbox(runner=run).esegui(pathlib.Path(d), "1/0")
        assert r["esito"] == "errore" and r["exit_code"] == 1


def test_timeout_termina_il_container():
    with tempfile.TemporaryDirectory() as d:
        run = RunnerFinto(scade=True)
        r = sandbox.Sandbox(runner=run, timeout=20).esegui(pathlib.Path(d), "while True: pass")
        assert r["esito"] == "timeout"
        kill = [c for c in run.chiamate if c[:2] == ["docker", "kill"]]
        assert len(kill) == 1, "il container deve essere terminato per nome"
        nome = run.chiamate[0][run.chiamate[0].index("--name") + 1]
        assert kill[0][-1] == nome


def test_troncamento_output():
    grande = b"x" * (sandbox.MAX_OUTPUT + 500)
    testo, troncato = sandbox.tronca(grande)
    assert troncato
    assert len(testo.encode("utf-8")) <= sandbox.MAX_OUTPUT + len("\n[output troncato]")
    assert sandbox.tronca(b"ok") == ("ok", False)


def test_docker_non_disponibile():
    assert sandbox.docker_disponibile(RunnerFinto(returncode=1)) is False


def test_integrazione_reale():
    if not sandbox.docker_disponibile():
        print("  saltato: Docker non attivo o immagine non presente")
        return
    with tempfile.TemporaryDirectory() as d:
        sb = sandbox.Sandbox()
        r = sb.esegui(pathlib.Path(d), "print(2+2)")
        assert r["esito"] == "ok" and r["output"].strip() == "4", r
        # la rete deve essere assente
        r = sb.esegui(pathlib.Path(d), (
            "import socket\n"
            "try:\n"
            "    socket.create_connection(('1.1.1.1', 80), timeout=3)\n"
            "    print('RETE')\n"
            "except OSError:\n"
            "    print('NO_RETE')\n"))
        assert "NO_RETE" in r["output"], r
        # le variabili dell'host non devono arrivare al container
        r = sb.esegui(pathlib.Path(d), "import os\nprint('OLLAMA' in os.environ)")
        assert r["output"].strip() == "False", r


if __name__ == "__main__":
    prove = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for p in prove:
        p()
        print(f"ok  {p.__name__}")
    print(f"PASS: {len(prove)} prove")
