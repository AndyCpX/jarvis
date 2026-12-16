"""Banco di valutazione: quanto bene il modello scrive codice che porta a termine compiti reali.

Per ogni compito e ogni ripetizione:
1. crea i file di ingresso in una cartella temporanea (come farebbe l'utente);
2. chiede al modello lo script (stesso modello e endpoint dell'agente);
3. esegue lo script nella sandbox Docker, senza rete;
4. applica i controlli del compito (ognuno separato, così si vede cosa fallisce).

Risultati in logs/banco-codice/<data-ora>/: risultati.jsonl, report.md, e per ogni prova
prompt, risposta, codice e output.

Uso:
  python scripts/banco_codice.py                       # modello, 3 ripetizioni per compito
  python scripts/banco_codice.py --ripetizioni 5
  python scripts/banco_codice.py --verifica-banco      # controlla i compiti con soluzioni di riferimento
  python scripts/banco_codice.py --solo somma_csv      # un compito solo

La chiave OLLAMA_API_KEY va impostata nel terminale da cui lanci lo script; non viene stampata.
"""
import argparse
import datetime as dt
import json
import pathlib
import random
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from hub.agents_config import resolve_agent  # noqa: E402
from hub.sandbox import Sandbox  # noqa: E402
from test_codice_csv import chiama_modello, estrai_codice  # noqa: E402

REGOLE_COMUNI = ("Usa solo la libreria standard di Python. Non usare input(). "
                 "Lavora nella cartella corrente. Rispondi solo con il codice, dentro un blocco ```python.")


# ---------------------------------------------------------------- compiti

def _vendite(rnd):
    nomi = ["Caffe", "The verde", "Biscotti", "Zucchero", "Latte", "Miele", "Farina", "Olio",
            "Pasta", "Sale", "Riso", "Cioccolato"]
    righe = []
    for n in nomi:
        q, p = rnd.randint(1, 9), rnd.randint(50, 1500)
        righe.append((n, q, p))
    return righe


def compito_somma_csv():
    def ingresso(rnd):
        righe = _vendite(rnd)
        testo = ["prodotto,quantita,prezzo,importo"]
        for n, q, p in righe:
            testo.append(f"{n},{q},{p / 100:.2f},{q * p / 100:.2f}")
        totale = sum(q * p for _, q, p in righe)
        return {"vendite.csv": "\n".join(testo) + "\n"}, {"totale": f"{totale / 100:.2f}",
                                                           "prodotti": [n for n, _, _ in righe]}

    prompt = ("Leggi vendite.csv (colonne prodotto, quantita, prezzo, importo). "
              "Calcola la somma di importo e scrivi risultato.csv con le stesse colonne più una riga "
              "finale con prodotto = TOTALE e importo = la somma (2 decimali). Stampa una riga per "
              "prodotto con il nome allineato a sinistra su 20 caratteri e l'importo a destra su 10 "
              "caratteri con 2 decimali, poi la riga TOTALE. " + REGOLE_COMUNI)

    def verifica(cartella, esito, atteso):
        csv_ = cartella / "risultato.csv"
        righe = csv_.read_text(encoding="utf-8").splitlines() if csv_.exists() else []
        tot = [r for r in righe if r.startswith("TOTALE")]
        out = esito.get("output", "")
        return [
            ("script terminato senza errori", esito["esito"] == "ok", esito["esito"]),
            ("risultato.csv con riga TOTALE corretta",
             bool(tot) and tot[0].split(",")[-1] == atteso["totale"],
             str(tot) or "nessuna riga"),
            ("tutti i prodotti stampati",
             all(p in out for p in atteso["prodotti"]), f"{sum(p in out for p in atteso['prodotti'])}/{len(atteso['prodotti'])}"),
            ("riga TOTALE stampata con il valore corretto",
             any(l.rstrip().endswith(atteso["totale"]) and l.startswith("TOTALE") for l in out.splitlines()),
             "riga TOTALE"),
        ]

    return {"nome": "somma_csv", "prompt": prompt, "ingresso": ingresso, "verifica": verifica}


def compito_filtro_csv():
    def ingresso(rnd):
        categorie = ["cibo", "casa", "viaggi"]
        righe = [(i, rnd.choice(categorie), rnd.randint(100, 9000)) for i in range(1, 21)]
        testo = ["id,categoria,importo"] + [f"{i},{c},{v / 100:.2f}" for i, c, v in righe]
        cibo = [(i, v) for i, c, v in righe if c == "cibo"]
        return {"ordini.csv": "\n".join(testo) + "\n"}, {
            "n": len(cibo), "totale": f"{sum(v for _, v in cibo) / 100:.2f}",
            "ids": [str(i) for i, _ in cibo]}

    prompt = ("Leggi ordini.csv (colonne id, categoria, importo). Seleziona le righe con categoria "
              "'cibo'. Scrivi cibo.csv con intestazione e solo quelle righe. Stampa il numero di righe "
              "selezionate e la somma degli importi con 2 decimali, su due righe distinte: "
              "'righe: N' e 'totale: X.XX'. " + REGOLE_COMUNI)

    def verifica(cartella, esito, atteso):
        f = cartella / "cibo.csv"
        righe = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
        ids = [r.split(",")[0] for r in righe[1:]]
        out = esito.get("output", "")
        return [
            ("script terminato senza errori", esito["esito"] == "ok", esito["esito"]),
            ("cibo.csv con le righe giuste", ids == atteso["ids"], f"{len(ids)} righe, attese {atteso['n']}"),
            ("numero di righe stampato", f"righe: {atteso['n']}" in out, "riga righe"),
            ("totale stampato corretto", f"totale: {atteso['totale']}" in out, "riga totale"),
        ]

    return {"nome": "filtro_csv", "prompt": prompt, "ingresso": ingresso, "verifica": verifica}


def compito_testo():
    def ingresso(rnd):
        parole = ["gatto", "cane", "casa", "sole", "mare", "gatto", "pane", "luna", "cane", "gatto",
                  "vento", "casa", "gatto", "fiume", "sole", "monte", "gatto", "cielo", "cane"]
        rnd.shuffle(parole)
        testo = " ".join(parole) + ".\nAltra riga, con punteggiatura!\n"
        import re
        tokens = re.findall(r"[a-zàèéìòù]+", testo.lower())
        conteggio = {}
        for t in tokens:
            conteggio[t] = conteggio.get(t, 0) + 1
        top = max(conteggio.items(), key=lambda kv: kv[1])
        return {"testo.txt": testo}, {"parole": len(tokens), "distinte": len(conteggio),
                                      "top": top[0], "top_n": top[1]}

    prompt = ("Leggi testo.txt. Conta le parole (sequenze di lettere, in minuscolo) e quante sono "
              "diverse. Stampa 'parole: N', 'distinte: M', e la parola più frequente con il suo "
              "numero come 'top: parola (K)'. " + REGOLE_COMUNI)

    def verifica(cartella, esito, atteso):
        out = esito.get("output", "")
        return [
            ("script terminato senza errori", esito["esito"] == "ok", esito["esito"]),
            ("numero di parole", f"parole: {atteso['parole']}" in out, f"atteso {atteso['parole']}"),
            ("numero di parole distinte", f"distinte: {atteso['distinte']}" in out, f"atteso {atteso['distinte']}"),
            ("parola più frequente", f"top: {atteso['top']} ({atteso['top_n']})" in out,
             f"atteso {atteso['top']} ({atteso['top_n']})"),
        ]

    return {"nome": "conteggio_testo", "prompt": prompt, "ingresso": ingresso, "verifica": verifica}


def compito_date():
    def ingresso(rnd):
        from datetime import date, timedelta
        righe, attesi = [], []
        for i in range(1, 9):
            inizio = date(2026, 1, 1) + timedelta(days=rnd.randint(0, 300))
            giorni = rnd.randint(1, 60)
            fine = inizio + timedelta(days=giorni)
            righe.append(f"{i},{inizio.isoformat()},{fine.isoformat()}")
            attesi.append((str(i), str(giorni)))
        return {"periodi.csv": "id,inizio,fine\n" + "\n".join(righe) + "\n"}, {
            "durate": attesi, "totale": str(sum(int(g) for _, g in attesi))}

    prompt = ("Leggi periodi.csv (colonne id, inizio, fine, date in formato AAAA-MM-GG). Calcola i "
              "giorni tra inizio e fine. Scrivi durate.csv con intestazione id,giorni. Stampa "
              "'totale giorni: N' con la somma. " + REGOLE_COMUNI)

    def verifica(cartella, esito, atteso):
        f = cartella / "durate.csv"
        righe = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
        ottenute = [tuple(r.split(",")) for r in righe[1:]]
        return [
            ("script terminato senza errori", esito["esito"] == "ok", esito["esito"]),
            ("durate.csv con i giorni corretti", ottenute == atteso["durate"],
             f"{sum(a == b for a, b in zip(ottenute, atteso['durate']))}/{len(atteso['durate'])} righe giuste"),
            ("totale stampato", f"totale giorni: {atteso['totale']}" in esito.get("output", ""),
             "riga totale"),
        ]

    return {"nome": "date_periodi", "prompt": prompt, "ingresso": ingresso, "verifica": verifica}


def compito_json_robusto():
    def ingresso(rnd):
        voci = [{"id": 1, "importo": 1250}, {"id": 2, "importo": "12,50"}, {"id": 3},
                {"id": 4, "importo": "abc"}, {"id": 5, "importo": 830}, {"id": 6, "importo": "7,05"},
                {"id": 7, "importo": None}]
        rnd.shuffle(voci)
        validi_c = []
        scartati = 0
        for v in voci:
            imp = v.get("importo")
            if isinstance(imp, (int, float)):
                validi_c.append(round(imp))
            elif isinstance(imp, str) and imp.replace(",", "").isdigit() and "," in imp:
                validi_c.append(round(float(imp.replace(",", ".")) * 100))
            else:
                scartati += 1
        totale = sum(validi_c)
        return {"ordini.json": json.dumps(voci, ensure_ascii=False)}, {
            "validi": len(validi_c), "scartati": scartati, "totale": f"{totale / 100:.2f}"}

    prompt = ("Leggi ordini.json: una lista di oggetti con id e importo. L'importo può essere un "
              "numero in centesimi (intero), una stringa in formato italiano come '12,50', mancante "
              "o non valido. Somma gli importi validi in euro. Scrivi report.txt con una sola riga: "
              "'validi=N scartati=M totale=X.XX'. Stampa la stessa riga. " + REGOLE_COMUNI)

    def verifica(cartella, esito, atteso):
        f = cartella / "report.txt"
        riga = f.read_text(encoding="utf-8").strip() if f.exists() else ""
        atteso_riga = f"validi={atteso['validi']} scartati={atteso['scartati']} totale={atteso['totale']}"
        return [
            ("script terminato senza errori", esito["esito"] == "ok", esito["esito"]),
            ("report.txt con i valori corretti", riga == atteso_riga, f"'{riga}' vs '{atteso_riga}'"),
            ("riga stampata", atteso_riga in esito.get("output", ""), "output"),
        ]

    return {"nome": "json_robusto", "prompt": prompt, "ingresso": ingresso, "verifica": verifica}


COMPITI = [compito_somma_csv, compito_filtro_csv, compito_testo, compito_date, compito_json_robusto]


# ---------------------------------------------------------------- soluzioni di riferimento

RIFERIMENTI = {
    "somma_csv": """import csv
with open('vendite.csv', encoding='utf-8') as f:
    righe = list(csv.DictReader(f))
tot = sum(round(float(r['importo']) * 100) for r in righe)
with open('risultato.csv', 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f)
    w.writerow(['prodotto', 'quantita', 'prezzo', 'importo'])
    for r in righe:
        w.writerow([r['prodotto'], r['quantita'], r['prezzo'], r['importo']])
    w.writerow(['TOTALE', '', '', f'{tot / 100:.2f}'])
for r in righe:
    print(f"{r['prodotto']:<20}{float(r['importo']):>10.2f}")
print(f"{'TOTALE':<20}{tot / 100:>10.2f}")
""",
    "filtro_csv": """import csv
with open('ordini.csv', encoding='utf-8') as f:
    righe = [r for r in csv.DictReader(f) if r['categoria'] == 'cibo']
with open('cibo.csv', 'w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'categoria', 'importo'])
    w.writeheader()
    w.writerows(righe)
print(f"righe: {len(righe)}")
print(f"totale: {sum(round(float(r['importo']) * 100) for r in righe) / 100:.2f}")
""",
    "conteggio_testo": """import re
from collections import Counter
with open('testo.txt', encoding='utf-8') as f:
    tokens = re.findall(r'[a-zàèéìòù]+', f.read().lower())
c = Counter(tokens)
parola, n = c.most_common(1)[0]
print(f"parole: {len(tokens)}")
print(f"distinte: {len(c)}")
print(f"top: {parola} ({n})")
""",
    "date_periodi": """import csv
from datetime import date
with open('periodi.csv', encoding='utf-8') as f:
    righe = list(csv.DictReader(f))
out = []
for r in righe:
    g = (date.fromisoformat(r['fine']) - date.fromisoformat(r['inizio'])).days
    out.append((r['id'], g))
with open('durate.csv', 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f)
    w.writerow(['id', 'giorni'])
    w.writerows(out)
print(f"totale giorni: {sum(g for _, g in out)}")
""",
    "json_robusto": """import json
voci = json.load(open('ordini.json', encoding='utf-8'))
validi, scartati = [], 0
for v in voci:
    imp = v.get('importo')
    if isinstance(imp, (int, float)):
        validi.append(round(imp))
    elif isinstance(imp, str) and ',' in imp and imp.replace(',', '').isdigit():
        validi.append(round(float(imp.replace(',', '.')) * 100))
    else:
        scartati += 1
riga = f"validi={len(validi)} scartati={scartati} totale={sum(validi) / 100:.2f}"
open('report.txt', 'w', encoding='utf-8').write(riga + '\\n')
print(riga)
""",
}


# ---------------------------------------------------------------- esecuzione

def esegui_prova(compito, rnd, codice_fn, cartella_tmp):
    """Crea gli ingressi, esegue il codice, applica i controlli. Restituisce il dettaglio."""
    ingresso, atteso = compito["ingresso"](rnd)
    cartella_in = cartella_tmp / "in"
    cartella_in.mkdir(parents=True, exist_ok=True)
    for nome, testo in ingresso.items():
        (cartella_in / nome).write_text(testo, encoding="utf-8")
    cartella_run = cartella_tmp / "run"
    codice = codice_fn()
    esito = Sandbox().esegui(cartella_run, codice, input_dir=cartella_in)
    controlli = compito["verifica"](cartella_run, esito, atteso)
    return codice, esito, controlli


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ripetizioni", type=int, default=3)
    ap.add_argument("--verifica-banco", action="store_true", help="usa le soluzioni di riferimento")
    ap.add_argument("--solo", help="nome di un compito")
    ap.add_argument("--seme", type=int, default=7, help="seme dei dati di prova")
    args = ap.parse_args()

    compiti = [c() for c in COMPITI]
    if args.solo:
        compiti = [c for c in compiti if c["nome"] == args.solo]
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    cartella_report = ROOT / "logs" / "banco-codice" / stamp
    cartella_report.mkdir(parents=True, exist_ok=True)

    agente = None if args.verifica_banco else resolve_agent(ROOT)
    risultati = []
    with tempfile.TemporaryDirectory(prefix="jarvis-banco-") as tmp:
        for compito in compiti:
            for r in range(args.ripetizioni if not args.verifica_banco else 1):
                rnd = random.Random(f"{args.seme}-{compito['nome']}-{r}")
                prova_dir = pathlib.Path(tmp) / f"{compito['nome']}-{r}"
                if args.verifica_banco:
                    codice_fn = lambda n=compito["nome"]: RIFERIMENTI[n]
                    risposta = "riferimento"
                else:
                    risposta = chiama_modello(compito["prompt"], agente.nome_modello, agente.base_url)
                    codice_fn = lambda t=risposta: estrai_codice(t)
                codice, esito, controlli = esegui_prova(compito, rnd, codice_fn, prova_dir)
                ok = all(c[1] for c in controlli)
                risultati.append({"compito": compito["nome"], "ripetizione": r, "ok": ok,
                                  "controlli": [{"nome": n, "ok": o, "dettaglio": d} for n, o, d in controlli],
                                  "durata_s": esito.get("durata_s"), "esito": esito["esito"]})
                prova = cartella_report / compito["nome"] / str(r)
                prova.mkdir(parents=True, exist_ok=True)
                (prova / "prompt.txt").write_text(compito["prompt"], encoding="utf-8")
                (prova / "risposta.txt").write_text(risposta, encoding="utf-8")
                (prova / "codice.py").write_text(codice, encoding="utf-8")
                (prova / "output.txt").write_text(esito.get("output", ""), encoding="utf-8")
                print(f"{compito['nome']} #{r}: {'PASS' if ok else 'FAIL'}", flush=True)

    (cartella_report / "risultati.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in risultati) + "\n", encoding="utf-8")
    righe = [f"# Banco di valutazione codice {stamp}", "",
             f"Modello: {'riferimento (verifica del banco)' if args.verifica_banco else agente.nome_modello}",
             f"Ripetizioni per compito: {args.ripetizioni if not args.verifica_banco else 1}", "",
             "| compito | prove | superate | tasso |", "|---|---|---|---|"]
    for compito in compiti:
        prove = [x for x in risultati if x["compito"] == compito["nome"]]
        n_ok = sum(x["ok"] for x in prove)
        righe.append(f"| {compito['nome']} | {len(prove)} | {n_ok} | {100 * n_ok / max(1, len(prove)):.0f}% |")
    tot = len(risultati)
    tot_ok = sum(x["ok"] for x in risultati)
    righe += ["", f"Totale: {tot_ok}/{tot} prove superate."]
    falliti = [(x["compito"], x["ripetizione"], c["nome"], c["dettaglio"])
               for x in risultati for c in x["controlli"] if not c["ok"]]
    if falliti:
        righe += ["", "## Controlli falliti"]
        righe += [f"- {c} #{r}: {n} ({d})" for c, r, n, d in falliti]
    (cartella_report / "report.md").write_text("\n".join(righe) + "\n", encoding="utf-8")
    print("\n".join(righe))
    print(f"\nReport: {cartella_report / 'report.md'}")


if __name__ == "__main__":
    main()
