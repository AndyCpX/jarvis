"""Test della ricerca in sola lettura sull'archivio WhatsApp.

Esecuzione: python tests/test_whatsapp_archivio.py
"""
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hub.whatsapp_archivio import AVVISO, MAX_RISULTATI, MAX_TESTO, cerca  # noqa: E402


def _archivio(base: pathlib.Path, righe: list[dict]) -> pathlib.Path:
    p = base / "inbox.jsonl"
    with p.open("w", encoding="utf-8") as f:
        for r in righe:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return p


def _msg(ricevuto, nome, testo):
    return {"ricevuto": ricevuto, "nome": nome, "da": "39@c.us", "testo": testo,
            "tipo": "testo", "affidabilita": "non_attendibile"}


def test_archivio_mancante_non_e_un_errore():
    with tempfile.TemporaryDirectory() as d:
        r = cerca(pathlib.Path(d) / "non_esiste.jsonl", "cena")
        assert r["messaggi"] == [] and "nota" in r


def test_ricerca_per_testo_senza_distinzione_di_maiuscole():
    with tempfile.TemporaryDirectory() as d:
        p = _archivio(pathlib.Path(d), [
            _msg("2026-12-10T10:00:00", "Marco", "Ci vediamo per la CENA venerdì"),
            _msg("2026-12-11T10:00:00", "Anna", "tutto bene"),
        ])
        r = cerca(p, "cena")
        assert r["totale_trovati"] == 1 and r["messaggi"][0]["da"] == "Marco"
        assert r["avviso"] == AVVISO


def test_ricerca_per_nome_del_mittente():
    with tempfile.TemporaryDirectory() as d:
        p = _archivio(pathlib.Path(d), [_msg("2026-12-10T10:00:00", "Marco Rossi", "ok")])
        assert cerca(p, "rossi")["totale_trovati"] == 1


def test_risultati_piu_recenti_e_limite():
    with tempfile.TemporaryDirectory() as d:
        p = _archivio(pathlib.Path(d), [_msg(f"2026-12-{g:02d}T10:00:00", "A", "appuntamento") for g in range(1, 9)])
        r = cerca(p, "appuntamento", limite=2)
        assert len(r["messaggi"]) == 2 and r["totale_trovati"] == 8
        assert r["messaggi"][0]["ricevuto"] > r["messaggi"][1]["ricevuto"]


def test_limite_massimo_rispettato():
    with tempfile.TemporaryDirectory() as d:
        p = _archivio(pathlib.Path(d), [_msg(f"2026-12-{g:02d}T10:00:00", "A", "x") for g in range(1, 15)])
        assert len(cerca(p, "x", limite=999)["messaggi"]) == MAX_RISULTATI


def test_testo_lungo_troncato():
    with tempfile.TemporaryDirectory() as d:
        p = _archivio(pathlib.Path(d), [_msg("2026-12-10T10:00:00", "A", "parola " * 200)])
        assert len(cerca(p, "parola")["messaggi"][0]["testo"]) == MAX_TESTO


def test_riga_corrotta_saltata():
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "inbox.jsonl"
        p.write_text('{non json\n' + json.dumps(_msg("2026-12-10T10:00:00", "A", "cena")) + "\n", encoding="utf-8")
        assert cerca(p, "cena")["totale_trovati"] == 1


def test_ricerca_vuota_rifiutata():
    with tempfile.TemporaryDirectory() as d:
        assert "error" in cerca(pathlib.Path(d) / "x.jsonl", "   ")


def test_la_ricerca_non_scrive_l_archivio():
    with tempfile.TemporaryDirectory() as d:
        p = _archivio(pathlib.Path(d), [_msg("2026-12-10T10:00:00", "A", "cena")])
        prima = p.read_bytes()
        cerca(p, "cena")
        assert p.read_bytes() == prima


if __name__ == "__main__":
    prove = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for p in prove:
        p()
        print(f"ok  {p.__name__}")
    print(f"PASS: {len(prove)} prove")
