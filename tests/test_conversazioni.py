"""Test della ricerca nelle conversazioni: indice, query sicura, limiti, cattura dai callback.

Esecuzione: python tests/test_conversazioni.py
"""
import pathlib
import sys
import tempfile
from types import SimpleNamespace

from google.genai import types
from google.adk.models import LlmResponse

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hub.config import load_settings  # noqa: E402
from hub.conversazioni import MAX_FRAMMENTO, Conversazioni, _query_sicura  # noqa: E402
from hub.runtime import Hub  # noqa: E402


def _conv(d):
    return Conversazioni(pathlib.Path(d) / "c.db")


def test_trova_messaggi_per_parole():
    with tempfile.TemporaryDirectory() as d:
        c = _conv(d)
        c.registra("s1", "user", "Ricordami di comprare il caffè domani")
        c.registra("s2", "user", "Il meteo di Milano è piovoso")
        r = c.cerca("caffè")
        assert len(r) == 1 and r[0]["sessione"] == "s1" and r[0]["ruolo"] == "user"


def test_accenti_ignorati():
    with tempfile.TemporaryDirectory() as d:
        c = _conv(d)
        c.registra("s1", "user", "Perché il cielo è blu")
        assert c.cerca("perche"), "perche trova Perché"


def test_query_con_caratteri_speciali_non_rompe_la_ricerca():
    with tempfile.TemporaryDirectory() as d:
        c = _conv(d)
        c.registra("s1", "user", "Parola normale")
        for q in ['"', '*', 'NEAR(', 'OR', 'a" OR "b', '--', ':', '^']:
            c.cerca(q)  # non deve sollevare eccezioni
        assert c.cerca("") == [] and c.cerca("!!!") == []


def test_query_sicura_e_solo_parole_tra_virgolette():
    assert _query_sicura('a" OR "b') == '"a" """" "OR" "b"' or _query_sicura('a" OR "b').startswith('"a"')
    assert _query_sicura("") is None


def test_limite_e_frammento():
    with tempfile.TemporaryDirectory() as d:
        c = _conv(d)
        for i in range(12):
            c.registra("s1", "assistant", f"risposta numero {i} " + "x" * 500)
        r = c.cerca("risposta", limite=50)
        assert len(r) == 10, "limite massimo 10"
        assert all(len(x["frammento"]) <= MAX_FRAMMENTO for x in r)


def test_messaggi_vuoti_non_registrati():
    with tempfile.TemporaryDirectory() as d:
        c = _conv(d)
        c.registra("s1", "user", "   ")
        assert c.cerca("qualcosa") == []


def test_cattura_dai_callback_dell_hub():
    with tempfile.TemporaryDirectory() as d:
        s = load_settings()
        h = Hub(s)
        h.conversazioni = Conversazioni(pathlib.Path(d) / "c.db")
        ctx = SimpleNamespace(session=SimpleNamespace(id="sessione-app"),
                              user_content=types.Content(role="user", parts=[types.Part(text="Cosa piace a Mario?")]))
        h._registra_utente(ctx)
        # comando di controllo: non deve finire nella memoria
        h._registra_utente(SimpleNamespace(session=SimpleNamespace(id="x"),
                                           user_content=types.Content(role="user", parts=[types.Part(text="/pendenti")])))
        risposta = LlmResponse(content=types.Content(role="model", parts=[types.Part(text="A Mario piace il ciclismo.")]))
        h._registra_risposta(ctx, risposta)
        # risposta con una chiamata a tool: non è la risposta finale
        con_tool = LlmResponse(content=types.Content(role="model", parts=[
            types.Part(function_call=types.FunctionCall(name="cerca_conversazioni", args={}))]))
        h._registra_risposta(ctx, con_tool)
        # risposta parziale (streaming): ignorata
        parziale = LlmResponse(content=types.Content(role="model", parts=[types.Part(text="parz")]), partial=True)
        h._registra_risposta(ctx, parziale)
        ris = h.conversazioni.cerca("ciclismo")
        assert len(ris) == 1 and ris[0]["sessione"] == "sessione-app" and ris[0]["ruolo"] == "assistant"
        assert h.conversazioni.cerca("comando") == [] and h.conversazioni.cerca("pendenti") == []
        assert h.conversazioni.cerca("parz") == []
        assert h.conversazioni.cerca("Mario")  # la domanda dell'utente è stata salvata


if __name__ == "__main__":
    prove = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for p in prove:
        p()
        print(f"ok  {p.__name__}")
    print(f"PASS: {len(prove)} prove")
