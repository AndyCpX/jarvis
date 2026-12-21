"""Test degli header per i server MCP HTTP: ${VAR} letta dall'ambiente, errore se manca.

Esecuzione: python tests/test_catalog_headers.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hub.catalog import _make_mcp, risolvi_header  # noqa: E402


def test_variabile_sostituita_dall_ambiente():
    res = risolvi_header({"Authorization": "Bearer ${TOKEN}"}, {"TOKEN": "abc123"})
    assert res == {"Authorization": "Bearer abc123"}, res


def test_valore_senza_segnaposto_invariato():
    res = risolvi_header({"X-Client": "jarvis"}, {})
    assert res == {"X-Client": "jarvis"}, res


def test_variabile_mancante_errore_esplicito():
    try:
        risolvi_header({"Authorization": "Bearer ${ASSENTE}"}, {})
    except ValueError as e:
        assert "ASSENTE" in str(e), e
        assert "Bearer" not in str(e), "il messaggio non deve mostrare il valore"
        return
    raise AssertionError("doveva fallire con variabile mancante")


def test_variabile_vuota_considerata_mancante():
    try:
        risolvi_header({"Authorization": "Bearer ${TOKEN}"}, {"TOKEN": ""})
    except ValueError:
        return
    raise AssertionError("una variabile vuota non deve passare")


def test_default_usato_se_variabile_manca_o_vuota():
    from hub.catalog import risolvi_valore
    assert risolvi_valore("${X:-http://a/mcp}", "url", {}) == "http://a/mcp"
    assert risolvi_valore("${X:-http://a/mcp}", "url", {"X": ""}) == "http://a/mcp"
    assert risolvi_valore("${X:-http://a/mcp}", "url", {"X": "http://b/mcp"}) == "http://b/mcp"


def test_url_senza_default_errore_se_manca():
    from hub.catalog import risolvi_valore
    try:
        risolvi_valore("${URL_ASSENTE}", "campo url", {})
    except ValueError as e:
        assert "URL_ASSENTE" in str(e)
        return
    raise AssertionError("una variabile senza default deve dare errore")


def test_make_mcp_http_con_header_costruisce_il_toolset():
    import os
    os.environ["JARVIS_TEST_TOKEN"] = "t"
    try:
        ts = _make_mcp("prova", {"transport": "http", "url": "http://127.0.0.1:9/mcp",
                                 "headers": {"Authorization": "Bearer ${JARVIS_TEST_TOKEN}"}})
        assert ts is not None
    finally:
        del os.environ["JARVIS_TEST_TOKEN"]


if __name__ == "__main__":
    prove = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for p in prove:
        p()
        print(f"ok  {p.__name__}")
    print(f"PASS: {len(prove)} prove")
