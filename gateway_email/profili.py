"""Profili email del gateway: caricamento e validazione da `profili.json`.

Ogni profilo ha un provider, un account e una modalità. In questo passo è ammessa
solo la modalità `read`: il gateway non ha nessuna operazione di invio.
"""
import json
import pathlib
import re

PROFILO_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
PROVIDER_AMMESSI = {"graph"}
MODALITA_AMMESSE = {"read", "send"}  # send: bozze e invio solo con conferma

CONFIG_DEFAULT = pathlib.Path(__file__).resolve().parent / "profili.json"


def carica_profili(percorso=CONFIG_DEFAULT) -> dict:
    """Legge e valida i profili. Errore esplicito se un campo è sbagliato."""
    dati = json.loads(pathlib.Path(percorso).read_text(encoding="utf-8"))
    profili = {}
    for nome, p in dati.items():
        if not PROFILO_RE.match(nome):
            raise ValueError(f"nome profilo non valido: {nome!r}")
        if p.get("provider") not in PROVIDER_AMMESSI:
            raise ValueError(f"profilo {nome}: provider non supportato")
        if p.get("modalita") not in MODALITA_AMMESSE:
            raise ValueError(f"profilo {nome}: modalità non supportata in questo passo")
        if not p.get("client_id_env"):
            raise ValueError(f"profilo {nome}: manca client_id_env")
        if not p.get("tenant") and not p.get("tenant_env"):
            raise ValueError(f"profilo {nome}: serve tenant oppure tenant_env")
        profili[nome] = dict(p)
    return profili
