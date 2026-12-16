"""Test di scrittura di codice: l'agente deve produrre uno script che elabora un CSV.

Flusso:
1. genera vendite.csv con dati noti (totale atteso calcolato qui, con centesimi interi);
2. chiede al modello (stesso modello e endpoint dell'agente) uno script Python che calcola
   il totale e impagina il risultato;
3. esegue lo script nella sandbox Docker (hub/sandbox.py), senza rete;
4. verifica l'output e il file risultato.csv;
5. salva prompt, risposta, codice, output e un report in logs/test-codice-csv/<stamp>/.

La chiave OLLAMA_API_KEY viene letta dall'ambiente e non viene mai stampata.

Uso:
  python scripts/test_codice_csv.py                  # chiama il modello
  python scripts/test_codice_csv.py --codice-noto f  # usa uno script già scritto (senza modello)
"""
import argparse
import datetime as dt
import os
import pathlib
import re
import sys
import tempfile

import httpx

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hub.agents_config import resolve_agent  # noqa: E402
from hub.sandbox import Sandbox  # noqa: E402

# Dati di prova: importi in centesimi, per calcolare il totale atteso senza errori di virgola mobile.
VENDITE = [
    ("Caffe", 3, 120), ("The verde", 2, 350), ("Biscotti", 5, 275), ("Zucchero", 1, 199),
    ("Latte", 6, 149), ("Miele", 2, 890), ("Farina", 4, 110), ("Olio", 1, 1250),
    ("Pasta", 8, 95), ("Sale", 3, 60), ("Riso", 2, 230), ("Cioccolato", 4, 325),
]
ATTESO_CENTESIMI = sum(q * p for _, q, p in VENDITE)
ATTESO = f"{ATTESO_CENTESIMI / 100:.2f}"

PROMPT = """Scrivi uno script Python completo e autonomo che:
1. legge il file vendite.csv nella cartella corrente. Colonne: prodotto, quantita, prezzo, importo (separatore virgola, con intestazione). Ogni importo è quantita * prezzo.
2. calcola la somma della colonna importo.
3. scrive risultato.csv con le stesse colonne, più una riga finale con prodotto = TOTALE e importo = la somma, con 2 decimali.
4. stampa a video una tabella di testo: una riga per prodotto, con il nome allineato a sinistra su 20 caratteri e l'importo allineato a destra su 10 caratteri con 2 decimali. Dopo le righe dei prodotti, una riga finale con TOTALE e la somma, allineata nello stesso modo.

Usa solo la libreria standard di Python. Non usare input(). Rispondi solo con il codice Python, dentro un blocco ```python."""


def crea_csv(cartella: pathlib.Path) -> pathlib.Path:
    righe = ["prodotto,quantita,prezzo,importo"]
    for nome, q, p in VENDITE:
        importo = q * p  # centesimi
        righe.append(f"{nome},{q},{p / 100:.2f},{importo / 100:.2f}")
    file = cartella / "vendite.csv"
    file.write_text("\n".join(righe) + "\n", encoding="utf-8")
    return file


def chiama_modello(prompt: str, modello: str, base_url: str) -> str:
    chiave = os.getenv("OLLAMA_API_KEY")
    if not chiave:
        raise SystemExit("OLLAMA_API_KEY non è impostata nel terminale da cui lanci lo script.")
    r = httpx.post(
        f"{base_url.rstrip('/')}/api/chat",
        headers={"Authorization": f"Bearer {chiave}"},
        json={"model": modello, "messages": [{"role": "user", "content": prompt}],
              "stream": False, "options": {"temperature": 0}},
        timeout=600,
    )
    r.raise_for_status()
    return r.json()["message"]["content"]


def estrai_codice(testo: str) -> str:
    m = re.search(r"```(?:python)?\s*\n(.*?)```", testo, re.S)
    return (m.group(1) if m else testo).strip() + "\n"


def verifica(cartella: pathlib.Path, esito: dict) -> list[tuple[str, bool, str]]:
    """Controlli separati, così si vede quale parte del compito non è riuscita."""
    out = esito.get("output", "")
    controlli = []
    controlli.append(("script terminato senza errori", esito["esito"] == "ok",
                      f"esito={esito['esito']} exit={esito.get('exit_code')}"))

    risultato = cartella / "risultato.csv"
    righe_csv = risultato.read_text(encoding="utf-8").splitlines() if risultato.exists() else []
    tot_csv = [r for r in righe_csv if r.startswith("TOTALE")]
    controlli.append(("risultato.csv con riga TOTALE", len(tot_csv) == 1, str(tot_csv)))
    valore_csv = tot_csv[0].split(",")[-1] if tot_csv else ""
    controlli.append(("totale in risultato.csv corretto", valore_csv == ATTESO,
                      f"atteso {ATTESO}, trovato {valore_csv or 'nessuno'}"))

    presenti = sum(1 for nome, _, _ in VENDITE if nome in out)
    controlli.append(("tutti i prodotti stampati", presenti == len(VENDITE),
                      f"{presenti}/{len(VENDITE)}"))

    righe_out = out.splitlines()
    riga_tot = next((r for r in reversed(righe_out) if "TOTALE" in r), "")
    controlli.append(("riga TOTALE stampata col valore corretto", riga_tot.rstrip().endswith(ATTESO),
                      riga_tot.rstrip() or "nessuna riga TOTALE"))

    allineate = all(
        any(r.rstrip().endswith(f"{p / 100:>10.2f}") for r in righe_out)
        for _, _, p in [(n, q, q * p) for n, q, p in VENDITE]
    )
    controlli.append(("importi allineati a destra (10 caratteri, 2 decimali)", allineate,
                      "controllo sulle righe dei prodotti"))
    return controlli


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--codice-noto", help="file .py da usare al posto del modello (test del banco)")
    args = ap.parse_args()

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    report_dir = ROOT / "logs" / "test-codice-csv" / stamp
    report_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="jarvis-csv-") as d:
        cartella = pathlib.Path(d)
        crea_csv(cartella)

        if args.codice_noto:
            risposta = pathlib.Path(args.codice_noto).read_text(encoding="utf-8")
            modello = "codice noto"
        else:
            agente = resolve_agent(ROOT)
            modello = agente.nome_modello
            risposta = chiama_modello(PROMPT, agente.nome_modello, agente.base_url)
        codice = estrai_codice(risposta)

        esito = Sandbox().esegui(cartella, codice)
        controlli = verifica(cartella, esito)

        (report_dir / "prompt.txt").write_text(PROMPT, encoding="utf-8")
        (report_dir / "risposta.txt").write_text(risposta, encoding="utf-8")
        (report_dir / "codice.py").write_text(codice, encoding="utf-8")
        (report_dir / "output.txt").write_text(esito.get("output", ""), encoding="utf-8")
        ok = all(c[1] for c in controlli)
        righe = [f"# Test codice CSV {stamp}", "", f"Modello: {modello}",
                 f"Esito sandbox: {esito['esito']}, durata {esito.get('durata_s')} s", ""]
        for nome, passato, dettaglio in controlli:
            righe.append(f"- {'OK' if passato else 'FALLITO'}: {nome} ({dettaglio})")
        righe += ["", f"Risultato complessivo: {'PASS' if ok else 'FAIL'}"]
        (report_dir / "report.md").write_text("\n".join(righe) + "\n", encoding="utf-8")

    print("\n".join(righe))
    print(f"\nReport: {report_dir / 'report.md'}")


if __name__ == "__main__":
    main()
