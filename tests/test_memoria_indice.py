"""Test offline dell'indice FTS5 della memoria. Esegui: python tests/test_memoria_indice.py"""
import pathlib
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from hub.memoria_indice import IndiceMemoria, _query_sicura  # noqa: E402


def _ws(base: pathlib.Path) -> pathlib.Path:
    ws = base / "workspace"
    (ws / "memory").mkdir(parents=True)
    (ws / "MEMORY.md").write_text("- Il riscaldamento è a pellet\n- Preferisce risposte brevi\n", encoding="utf-8")
    (ws / "memory" / "2026-12-20.md").write_text("- 09:10 temperatura di casa 19 gradi\n", encoding="utf-8")
    return ws


def test_ricerca_con_prefisso_e_file():
    with tempfile.TemporaryDirectory() as tmp:
        base = pathlib.Path(tmp)
        idx = IndiceMemoria(base / "idx.db", _ws(base))
        risultati = idx.cerca("temperat")
        assert any(r["file"] == "2026-12-20.md" and "temperatura" in r["riga"] for r in risultati), risultati
        assert any(r["file"] == "MEMORY.md" for r in idx.cerca("pellet")), "MEMORY.md non indicizzato"
        print("  ricerca con prefisso e file di origine: OK")


def test_query_non_sintassi_fts():
    with tempfile.TemporaryDirectory() as tmp:
        base = pathlib.Path(tmp)
        idx = IndiceMemoria(base / "idx.db", _ws(base))
        assert idx.cerca("") == []
        assert idx.cerca("   ") == []
        assert idx.cerca('OR NOT "') == [], "la sintassi FTS5 non deve essere interpretata"
        # OR è una parola come le altre: con AND non esiste una riga che contenga "or"
        assert idx.cerca("pellet OR") == [], "OR non deve diventare un operatore"
        assert _query_sicura('a"b') == '"a"* "b"*', "le virgolette non devono arrivare alla query"
        print("  query con sintassi FTS5 trattata come testo: OK")


def test_aggiornamento_e_cancellazione():
    with tempfile.TemporaryDirectory() as tmp:
        base = pathlib.Path(tmp)
        ws = _ws(base)
        idx = IndiceMemoria(base / "idx.db", ws)
        assert idx.cerca("ventilatore") == []
        time.sleep(0.02)
        p = ws / "memory" / "2026-12-20.md"
        p.write_text("- 09:10 temperatura di casa 19 gradi\n- ventilatore in cucina\n", encoding="utf-8")
        assert any("ventilatore" in r["riga"] for r in idx.cerca("ventilatore")), "modifica non reindicizzata"
        (ws / "memory" / "2026-12-20.md").unlink()
        assert idx.cerca("ventilatore") == [], "file cancellato ancora nell'indice"
        print("  aggiornamento e rimozione dei file: OK")


def test_indice_ricostruibile_da_zero():
    with tempfile.TemporaryDirectory() as tmp:
        base = pathlib.Path(tmp)
        ws = _ws(base)
        IndiceMemoria(base / "idx.db", ws).cerca("pellet")
        (base / "idx.db").unlink()
        assert any(r["file"] == "MEMORY.md" for r in IndiceMemoria(base / "idx.db", ws).cerca("pellet"))
        print("  indice ricostruibile dai file: OK")


if __name__ == "__main__":
    test_ricerca_con_prefisso_e_file()
    test_query_non_sintassi_fts()
    test_aggiornamento_e_cancellazione()
    test_indice_ricostruibile_da_zero()
    print("Test indice memoria passati.")
