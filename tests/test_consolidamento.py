"""Test offline del consolidamento memoria. Esegui: python tests/test_consolidamento.py"""
import datetime as dt
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from hub.consolidamento import ISTRUZIONE_CONSOLIDAMENTO  # noqa: E402
from hub.feedback import Feedback  # noqa: E402
from hub.memory import make_memory_tools  # noqa: E402


def _strumento(tools, nome):
    return next(t for t in tools if t.__name__ == nome)


def _base(tmp: pathlib.Path) -> pathlib.Path:
    ws = tmp / "workspace"
    (ws / "memory").mkdir(parents=True)
    (ws / "MEMORY.md").write_text("- Il riscaldamento è a pellet\n", encoding="utf-8")
    (ws / "USER.md").write_text("- Preferisce risposte brevi\n", encoding="utf-8")
    oggi = dt.date.today()
    (ws / "memory" / f"{oggi:%Y-%m-%d}.md").write_text("- 09:00 nota di oggi\n", encoding="utf-8")
    (ws / "memory" / f"{oggi - dt.timedelta(days=2):%Y-%m-%d}.md").write_text("- nota di due giorni fa\n", encoding="utf-8")
    (ws / "memory" / f"{oggi - dt.timedelta(days=30):%Y-%m-%d}.md").write_text("- nota vecchia\n", encoding="utf-8")
    return ws


def test_memoria_recente_solo_giorni_richiesti():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        _base(tmp)
        tools = make_memory_tools(tmp, tmp / "idx.db")
        r = _strumento(tools, "memoria_recente")(giorni=7)
        testi = " ".join(" ".join(v) for v in r["note"].values())
        assert "nota di oggi" in testi and "nota di due giorni fa" in testi, r
        assert "nota vecchia" not in testi, "letti giorni oltre la finestra"
        assert r["righe"] == sum(len(v) for v in r["note"].values())
        print("  memoria_recente: finestra di giorni rispettata: OK")


def test_memoria_recente_limita_le_righe():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        ws = _base(tmp)
        grande = "\n".join(f"- riga {i}" for i in range(500))
        (ws / "memory" / f"{dt.date.today():%Y-%m-%d}.md").write_text(grande, encoding="utf-8")
        tools = make_memory_tools(tmp, tmp / "idx.db")
        r = _strumento(tools, "memoria_recente")(giorni=14)
        assert r["righe"] <= 200, r["righe"]
        print("  memoria_recente: righe limitate: OK")


def test_proposta_non_duplicata_e_non_gia_presente():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        ws = _base(tmp)
        fb = Feedback(tmp / "data", ws)
        a = fb.proponi("USER.md", "Usa il sistema metrico", "preferenza espressa")
        b = fb.proponi("USER.md", "Usa il sistema metrico", "preferenza espressa")
        assert a.get("ok") and b.get("id") == a["id"], (a, b)
        assert len(fb.pendenti()) == 1, "proposta duplicata in coda"
        gia = fb.proponi("MEMORY.md", "Il riscaldamento è a pellet", "fatto")
        assert "error" in gia and "già presente" in gia["error"], gia
        print("  proposte: niente duplicati e niente voci già presenti: OK")


def test_istruzione_usa_strumenti_reali():
    assert "memoria_recente" in ISTRUZIONE_CONSOLIDAMENTO
    assert "proponi_modifica" in ISTRUZIONE_CONSOLIDAMENTO
    assert "Nessuna proposta" in ISTRUZIONE_CONSOLIDAMENTO
    print("  istruzione: nomi degli strumenti corretti: OK")


if __name__ == "__main__":
    test_memoria_recente_solo_giorni_richiesti()
    test_memoria_recente_limita_le_righe()
    test_proposta_non_duplicata_e_non_gia_presente()
    test_istruzione_usa_strumenti_reali()
    print("Test consolidamento passati.")
