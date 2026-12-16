"""Esecuzione di script Python in un container Docker isolato.

Parametri fissi (vedi docs/esecuzione-codice.md):
- immagine con tag fisso, senza rete, filesystem di sola lettura salvo /tmp e /work
- nessuna variabile d'ambiente dell'host (nessun -e, nessun --env-file)
- memoria 256 MB, 1 CPU, 64 processi, capability tolte
- timeout 20 secondi: alla scadenza il container viene terminato per nome
- output troncato a 8 KB

Il comando è costruito da una funzione pura (costruisci_comando), così i suoi parametri
si testano senza Docker.
"""
import pathlib
import subprocess
import time
import uuid

IMMAGINE = "python:3.12-slim"
TIMEOUT_S = 20
MAX_OUTPUT = 8 * 1024
MEMORIA = "256m"
CPU = "1"
PROCESSI = "64"


def costruisci_comando(workdir: pathlib.Path, nome: str, script: str = "main.py") -> list[str]:
    """Argomenti del comando docker run. Non contiene variabili d'ambiente né rete."""
    return [
        "docker", "run", "--rm",
        "--name", nome,
        "--network", "none",
        "--read-only",
        "--tmpfs", "/tmp:rw,size=64m",
        "--memory", MEMORIA,
        "--cpus", CPU,
        "--pids-limit", PROCESSI,
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "-v", f"{workdir.resolve()}:/work:rw",
        "-w", "/work",
        IMMAGINE,
        "python", "-I", script,
    ]


def tronca(testo: bytes, limite: int = MAX_OUTPUT) -> tuple[str, bool]:
    """Decodifica l'output e lo tronca a `limite` byte. Restituisce (testo, troncato)."""
    if len(testo) <= limite:
        return testo.decode("utf-8", errors="replace"), False
    return testo[:limite].decode("utf-8", errors="replace") + "\n[output troncato]", True


class Sandbox:
    def __init__(self, runner=subprocess.run, timeout: int = TIMEOUT_S):
        # runner è iniettabile: i test usano un finto runner, senza Docker.
        self.runner = runner
        self.timeout = timeout

    def esegui(self, workdir: pathlib.Path, codice: str, script: str = "main.py",
               input_dir: pathlib.Path | None = None) -> dict:
        workdir.mkdir(parents=True, exist_ok=True)
        # I file in ingresso sono COPIATI nella cartella di lavoro: l'originale resta intatto.
        ingresso = copia_ingresso(input_dir, workdir) if input_dir else []
        (workdir / script).write_text(codice, encoding="utf-8")
        nome = f"jarvis-sbx-{uuid.uuid4().hex[:12]}"
        inizio = time.monotonic()
        try:
            r = self.runner(
                costruisci_comando(workdir, nome, script),
                capture_output=True,
                timeout=self.timeout,
            )
        except subprocess.TimeoutExpired:
            # subprocess ferma solo il client docker: il container va terminato per nome.
            self.runner(["docker", "kill", nome], capture_output=True)
            return {"esito": "timeout", "exit_code": None, "output": "", "troncato": False,
                    "durata_s": round(time.monotonic() - inizio, 2)}

        output, troncato = tronca((r.stdout or b"") + (r.stderr or b""))
        return {
            "esito": "ok" if r.returncode == 0 else "errore",
            "exit_code": r.returncode,
            "output": output,
            "troncato": troncato,
            "durata_s": round(time.monotonic() - inizio, 2),
            "file_prodotti": file_prodotti(workdir, ingresso + [script]),
        }


def copia_ingresso(input_dir: pathlib.Path, workdir: pathlib.Path) -> list[str]:
    """Copia i file (non le cartelle) di input_dir in workdir. Restituisce i nomi copiati."""
    copiati = []
    if not input_dir.is_dir():
        return copiati
    for f in sorted(input_dir.iterdir()):
        if f.is_file():
            (workdir / f.name).write_bytes(f.read_bytes())
            copiati.append(f.name)
    return copiati


def file_prodotti(workdir: pathlib.Path, escludi: list[str]) -> list[str]:
    """Nomi dei file creati dallo script (esclusi ingresso e script)."""
    return sorted(f.name for f in workdir.iterdir()
                  if f.is_file() and f.name not in escludi)


def docker_disponibile(runner=subprocess.run) -> bool:
    """Vero se il motore Docker risponde e l'immagine è presente localmente."""
    try:
        if runner(["docker", "info", "--format", "{{.ServerVersion}}"],
                  capture_output=True, timeout=30).returncode != 0:
            return False
        return runner(["docker", "image", "inspect", IMMAGINE],
                      capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
