"""Test del gateway email (sola lettura): profili, Graph finto, audit, Bearer, server MCP.

Nessuna rete, nessun account Microsoft: httpx.MockTransport simula Graph e login.

Esecuzione: python tests/test_gateway_email.py
"""
import asyncio
import json
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from gateway_email.app import AutenticazioneBearer, Gateway, crea_mcp_server  # noqa: E402
from gateway_email.audit import Audit  # noqa: E402
from gateway_email.graph import (  # noqa: E402
    SCOPE_INVIO, ArchivioToken, ErroreAuth, GraphMail, device_code_attendi, device_code_avvia,
)
from gateway_email.profili import carica_profili  # noqa: E402


def _tmp() -> pathlib.Path:
    return pathlib.Path(tempfile.mkdtemp(prefix="gw-email-"))


def _profilo_json(tmp: pathlib.Path, **cambi) -> pathlib.Path:
    base = {"provider": "graph", "account": "p", "tenant": "consumers",
            "modalita": "read", "client_id_env": "X"}
    base.update(cambi)
    f = tmp / "profili.json"
    f.write_text(json.dumps({"outlook-personale": base}), encoding="utf-8")
    return f


def _mock_graph(refresh_nuovo="rt-2", messaggi=None, corpo_testo="Ciao, testo"):
    """Simula login (refresh) e Graph. Registra le chiamate per le asserzioni."""
    chiamate = []
    messaggi = messaggi if messaggi is not None else [{
        "id": "AAMk-1=", "subject": "Oggetto di prova",
        "from": {"emailAddress": {"address": "mitt@example.com"}},
        "receivedDateTime": "2026-12-18T07:00:00Z", "isRead": False,
    }]

    def gestore(req: httpx.Request) -> httpx.Response:
        chiamate.append((req.method, str(req.url), dict(req.headers)))
        if "/oauth2/v2.0/token" in str(req.url):
            return httpx.Response(200, json={"access_token": "at-1", "expires_in": 3600,
                                             "refresh_token": refresh_nuovo})
        if "/me/mailFolders/inbox/messages" in str(req.url):
            return httpx.Response(200, json={"value": messaggi})
        if "/me/messages/" in str(req.url):
            return httpx.Response(200, json={**messaggi[0],
                                             "body": {"content": corpo_testo}})
        return httpx.Response(404)

    return httpx.MockTransport(gestore), chiamate


def test_profili_validi_e_errori():
    tmp = _tmp()
    ok = carica_profili(_profilo_json(tmp))
    assert "outlook-personale" in ok and ok["outlook-personale"]["modalita"] == "read"
    for cambio in ({"modalita": "tutto"}, {"provider": "imap"}, {"client_id_env": ""}):
        try:
            carica_profili(_profilo_json(tmp, **cambio))
        except ValueError:
            continue
        raise AssertionError(f"doveva fallire: {cambio}")


def _con_env(valori: dict, fn):
    """Imposta le variabili (None = rimossa), esegue fn, poi ripristina."""
    precedenti = {k: os.environ.get(k) for k in valori}
    try:
        for k, v in valori.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        return fn()
    finally:
        for k, v in precedenti.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_profilo_senza_tenant_non_valido():
    tmp = _tmp()
    f = tmp / "p.json"
    f.write_text(json.dumps({"profilo-prova": {"provider": "graph", "modalita": "read",
                                    "client_id_env": "X"}}), encoding="utf-8")
    try:
        carica_profili(f)
    except ValueError as e:
        assert "tenant" in str(e)
        return
    raise AssertionError("senza tenant né tenant_env doveva fallire")


def test_profilo_aziendale_spento_senza_variabili():
    from gateway_email.app import _config_da_ambiente
    valori = {"AZURE_CLIENT_ID_OUTLOOK_PERSONALE": "cid-p",
              "AZURE_CLIENT_ID_OUTLOOK_AZIENDALE": None,
              "AZURE_TENANT_OUTLOOK_AZIENDALE": None,
              "GATEWAY_STATO_DIR": str(_tmp())}
    _, _, profili, _ = _con_env(valori, _config_da_ambiente)
    assert "outlook-personale" in profili
    assert "outlook-aziendale" not in profili, "senza variabili il profilo resta spento"


def test_profilo_aziendale_attivo_con_tenant_da_ambiente():
    from gateway_email.app import _config_da_ambiente
    valori = {"AZURE_CLIENT_ID_OUTLOOK_PERSONALE": "cid-p",
              "AZURE_CLIENT_ID_OUTLOOK_AZIENDALE": "cid-a",
              "AZURE_TENANT_OUTLOOK_AZIENDALE": "tenant-di-prova",
              "GATEWAY_STATO_DIR": str(_tmp())}
    _, _, profili, ids = _con_env(valori, _config_da_ambiente)
    assert profili["outlook-aziendale"]["tenant"] == "tenant-di-prova"
    assert ids["outlook-aziendale"] == "cid-a"
    assert profili["outlook-personale"]["tenant"] == "consumers"


def test_archivio_token_scrittura_atomica():
    arch = ArchivioToken(_tmp())
    assert arch.leggi("p") is None
    arch.salva("p", {"refresh_token": "rt-a"})
    assert arch.leggi("p") == {"refresh_token": "rt-a"}


def test_device_code_flow_con_attesa():
    tmp = _tmp()
    stato = {"n": 0}

    def gestore(req):
        if req.url.path.endswith("/devicecode"):
            return httpx.Response(200, json={"device_code": "dc", "user_code": "ABCD",
                                             "verification_uri": "https://x", "interval": 1,
                                             "expires_in": 60, "message": "vai su x"})
        stato["n"] += 1
        if stato["n"] == 1:
            return httpx.Response(400, json={"error": "authorization_pending"})
        return httpx.Response(200, json={"refresh_token": "rt-dc", "access_token": "a"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(gestore)) as http:
            avvio = await device_code_avvia(http, "consumers", "cid")
            assert avvio["user_code"] == "ABCD"
            senza_pausa = asyncio.sleep  # sostituito sotto
            async def nop(_s):
                return None
            dati = await device_code_attendi(http, "consumers", "cid", avvio, pausa=nop)
            assert dati["refresh_token"] == "rt-dc"
    asyncio.run(run())
    assert stato["n"] == 2


def test_graph_rinnovo_riscrive_refresh_token_ruotato():
    tmp = _tmp()
    arch = ArchivioToken(tmp)
    arch.salva("p", {"refresh_token": "rt-1"})
    transport, chiamate = _mock_graph(refresh_nuovo="rt-2")

    async def run():
        async with httpx.AsyncClient(transport=transport) as http:
            m = GraphMail(http, "p", "consumers", "cid", arch)
            righe = await m.elenca(3)
            assert righe[0]["oggetto"] == "Oggetto di prova"
            assert righe[0]["mittente"] == "mitt@example.com"
            assert righe[0]["letto"] is False
    asyncio.run(run())
    assert arch.leggi("p") == {"refresh_token": "rt-2"}, "il refresh ruotato va salvato"
    # Il token di accesso va nelle chiamate Graph, non nei log né nel file.
    graph = [c for c in chiamate if "graph.microsoft.com" in c[1]]
    assert graph and graph[0][2]["authorization"] == "Bearer at-1"
    assert "at-1" not in (tmp / "p.json").read_text(encoding="utf-8")


def test_graph_limite_limitato_e_id_validato():
    tmp = _tmp()
    arch = ArchivioToken(tmp)
    arch.salva("p", {"refresh_token": "rt-1"})
    transport, chiamate = _mock_graph()

    async def run():
        async with httpx.AsyncClient(transport=transport) as http:
            m = GraphMail(http, "p", "consumers", "cid", arch)
            await m.elenca(9999)
            try:
                await m.leggi("../../evil")
            except ValueError:
                return
            raise AssertionError("id non valido doveva essere respinto")
    asyncio.run(run())
    top = [c for c in chiamate if "messages" in c[1] and "top=" in c[1]]
    assert top, chiamate
    assert "top=20" in top[0][1] and "top=9999" not in top[0][1], top[0][1]


def test_graph_lettura_corpo_come_testo():
    tmp = _tmp()
    arch = ArchivioToken(tmp)
    arch.salva("p", {"refresh_token": "rt-1"})
    transport, _ = _mock_graph(corpo_testo="contenuto")

    async def run():
        async with httpx.AsyncClient(transport=transport) as http:
            m = GraphMail(http, "p", "consumers", "cid", arch)
            msg = await m.leggi("AAMk-1=")
            assert msg["corpo"] == "contenuto"
    asyncio.run(run())


def test_gateway_audit_senza_contenuti():
    tmp = _tmp()
    arch = ArchivioToken(tmp)
    arch.salva("outlook-personale", {"refresh_token": "rt-1"})
    transport, _ = _mock_graph()
    audit = Audit(tmp / "audit.jsonl")
    profili = carica_profili(_profilo_json(tmp))

    async def run():
        async with httpx.AsyncClient(transport=transport) as http:
            gw = Gateway(profili, lambda n: GraphMail(http, n, "consumers", "cid", arch), audit)
            risposta = await gw.mail_elenca("outlook-personale", 5)
            assert "avviso" in risposta and risposta["dati"][0]["oggetto"] == "Oggetto di prova"
            try:
                await gw.mail_elenca("sconosciuto", 5)
            except ValueError:
                pass
            else:
                raise AssertionError("profilo sconosciuto doveva fallire")
    asyncio.run(run())
    righe = (tmp / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(righe) == 1, righe  # il profilo sconosciuto non passa dall'audit
    testo = (tmp / "audit.jsonl").read_text(encoding="utf-8")
    for vietato in ("Oggetto di prova", "mitt@example.com", "rt-1", "at-1"):
        assert vietato not in testo, f"l'audit non deve contenere {vietato}"
    assert json.loads(righe[0])["esito"] == "ok"


def test_gateway_errore_auth_registrato():
    tmp = _tmp()  # nessun token salvato: login non eseguito
    audit = Audit(tmp / "audit.jsonl")
    profili = carica_profili(_profilo_json(tmp))
    transport, _ = _mock_graph()

    async def run():
        async with httpx.AsyncClient(transport=transport) as http:
            arch = ArchivioToken(tmp)
            gw = Gateway(profili, lambda n: GraphMail(http, n, "consumers", "cid", arch), audit)
            try:
                await gw.mail_elenca("outlook-personale", 2)
            except ErroreAuth:
                return
            raise AssertionError("doveva fallire per login mancante")
    asyncio.run(run())
    riga = json.loads((tmp / "audit.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert riga["esito"] == "errore" and riga["tipo_errore"] == "auth"


def test_bearer_richiede_token():
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route
    from starlette.testclient import TestClient

    app = Starlette(routes=[Route("/", lambda r: PlainTextResponse("ok"))])
    client = TestClient(AutenticazioneBearer(app, "segreto-123"))
    assert client.get("/").status_code == 401
    assert client.get("/", headers={"Authorization": "Bearer sbagliato"}).status_code == 401
    assert client.get("/", headers={"Authorization": "Bearer segreto-123"}).status_code == 200


def test_bearer_senza_token_non_parte():
    from starlette.applications import Starlette
    try:
        AutenticazioneBearer(Starlette(), "")
    except RuntimeError:
        return
    raise AssertionError("senza GATEWAY_TOKEN il gateway non deve partire")


def test_server_mcp_espone_solo_tool_di_lettura():
    tmp = _tmp()
    gw = Gateway(carica_profili(_profilo_json(tmp)), lambda n: None, Audit(tmp / "a.jsonl"))
    server = crea_mcp_server(gw)
    app = server.streamable_http_app()
    assert app is not None
    nomi = {t.name for t in server._tool_manager.list_tools()}
    assert nomi == {"profili_elenca", "mail_elenca", "mail_leggi", "mail_prepara_invio"}, nomi
    # Il modello non deve avere nessun tool che invia direttamente.
    assert not any("invia" in n and "prepara" not in n for n in nomi), nomi


def _mock_invio(fallisci_invio=False):
    """Graph finto per bozze e invio. Registra le chiamate POST."""
    chiamate = []

    def gestore(req: httpx.Request) -> httpx.Response:
        chiamate.append((req.method, req.url.path))
        if "/oauth2/v2.0/token" in str(req.url):
            return httpx.Response(200, json={"access_token": "at-1", "expires_in": 3600,
                                             "refresh_token": "rt-2"})
        if req.method == "POST" and req.url.path.endswith("/me/messages"):
            return httpx.Response(201, json={"id": "draft-1"})
        if req.method == "POST" and req.url.path.endswith("/send"):
            if fallisci_invio:
                return httpx.Response(500)
            return httpx.Response(202)
        return httpx.Response(404)

    return httpx.MockTransport(gestore), chiamate


def _gw_invio(tmp, transport, clock=None):
    arch = ArchivioToken(tmp)
    arch.salva("outlook-personale", {"refresh_token": "rt-1"})
    audit = Audit(tmp / "audit.jsonl")
    profili = carica_profili(_profilo_json(tmp, modalita="send"))
    http = httpx.AsyncClient(transport=transport)
    gw = Gateway(profili, lambda n: GraphMail(http, n, "consumers", "cid", arch, SCOPE_INVIO),
                 audit, clock=clock)
    return gw


def _invii_chiamati(chiamate):
    return [c for c in chiamate if c[0] == "POST" and c[1].endswith("/send")]


def test_invio_prepara_crea_bozza_senza_inviare():
    tmp = _tmp()
    transport, chiamate = _mock_invio()
    gw = _gw_invio(tmp, transport)

    async def run():
        esito = await gw.mail_prepara_invio("outlook-personale", ["a@example.com"], [],
                                            "Oggetto", "Corpo del messaggio")
        assert esito["stato"] == "in_attesa"
        assert "hash" not in json.dumps(esito) and "Corpo" not in json.dumps(esito), esito
    asyncio.run(run())
    assert not _invii_chiamati(chiamate), "prepara non deve inviare"
    assert any(c[0] == "POST" and c[1].endswith("/me/messages") for c in chiamate)


def test_invio_prepara_rifiutato_in_sola_lettura():
    tmp = _tmp()
    arch = ArchivioToken(tmp)
    arch.salva("outlook-personale", {"refresh_token": "rt-1"})
    profili = carica_profili(_profilo_json(tmp))  # modalita read
    transport, _ = _mock_invio()
    http = httpx.AsyncClient(transport=transport)
    gw = Gateway(profili, lambda n: GraphMail(http, n, "consumers", "cid", arch), Audit(tmp / "a.jsonl"))

    async def run():
        try:
            await gw.mail_prepara_invio("outlook-personale", ["a@example.com"], [], "Ogg", "Testo")
        except ValueError:
            return
        raise AssertionError("in sola lettura la preparazione deve essere rifiutata")
    asyncio.run(run())


def test_invio_conferma_invia_una_sola_volta():
    tmp = _tmp()
    transport, chiamate = _mock_invio()
    gw = _gw_invio(tmp, transport)

    async def run():
        esito = await gw.mail_prepara_invio("outlook-personale", ["a@example.com"], [],
                                            "Oggetto", "Corpo")
        pend = gw.invii.pendenti()
        assert len(pend) == 1 and pend[0]["oggetto"] == "Oggetto" and pend[0]["corpo"] == "Corpo"
        prefisso = pend[0]["prefisso_conferma"]
        assert len(prefisso) == 8
        assert (await gw.invii.approva(esito["id"], prefisso)) == {"stato": "inviata"}
        secondo = await gw.invii.approva(esito["id"], prefisso)
        assert "errore" in secondo, "la richiesta si approva una sola volta"
    asyncio.run(run())
    assert len(_invii_chiamati(chiamate)) == 1, chiamate


def test_invio_prefisso_errato_non_invia():
    tmp = _tmp()
    transport, chiamate = _mock_invio()
    gw = _gw_invio(tmp, transport)

    async def run():
        esito = await gw.mail_prepara_invio("outlook-personale", ["a@example.com"], [], "O", "C")
        assert "errore" in await gw.invii.approva(esito["id"], "00000000")
        assert "errore" in await gw.invii.approva(esito["id"], "abc")  # troppo corto
        assert len(gw.invii.pendenti()) == 1, "la richiesta resta in attesa"
    asyncio.run(run())
    assert not _invii_chiamati(chiamate)


def test_invio_scaduto_non_invia():
    tmp = _tmp()
    transport, chiamate = _mock_invio()
    orologio = {"t": 1000.0}
    gw = _gw_invio(tmp, transport, clock=lambda: orologio["t"])

    async def run():
        esito = await gw.mail_prepara_invio("outlook-personale", ["a@example.com"], [], "O", "C")
        prefisso = gw.invii.pendenti()[0]["prefisso_conferma"]
        orologio["t"] += 601
        assert "scaduta" in (await gw.invii.approva(esito["id"], prefisso))["errore"]
    asyncio.run(run())
    assert not _invii_chiamati(chiamate)


def test_invio_contenuto_alterato_bloccato():
    tmp = _tmp()
    transport, chiamate = _mock_invio()
    gw = _gw_invio(tmp, transport)

    async def run():
        esito = await gw.mail_prepara_invio("outlook-personale", ["a@example.com"], [], "O", "Corpo")
        prefisso = gw.invii.pendenti()[0]["prefisso_conferma"]
        gw.invii._richieste[esito["id"]]["corpo"] = "Corpo modificato dopo la conferma"
        assert "alterato" in (await gw.invii.approva(esito["id"], prefisso))["errore"]
    asyncio.run(run())
    assert not _invii_chiamati(chiamate)


def test_invio_fallito_non_rispedisce():
    tmp = _tmp()
    transport, chiamate = _mock_invio(fallisci_invio=True)
    gw = _gw_invio(tmp, transport)

    async def run():
        esito = await gw.mail_prepara_invio("outlook-personale", ["a@example.com"], [], "O", "C")
        prefisso = gw.invii.pendenti()[0]["prefisso_conferma"]
        assert "errore" in await gw.invii.approva(esito["id"], prefisso)
        assert "errore" in await gw.invii.approva(esito["id"], prefisso), "niente nuovo tentativo"
    asyncio.run(run())
    assert len(_invii_chiamati(chiamate)) == 1


def test_invio_audit_senza_contenuti():
    tmp = _tmp()
    transport, _ = _mock_invio()
    gw = _gw_invio(tmp, transport)

    async def run():
        esito = await gw.mail_prepara_invio("outlook-personale", ["segreto@example.com"], [],
                                            "Oggetto riservato", "Testo riservato")
        prefisso = gw.invii.pendenti()[0]["prefisso_conferma"]
        await gw.invii.approva(esito["id"], prefisso)
    asyncio.run(run())
    testo = (tmp / "audit.jsonl").read_text(encoding="utf-8")
    for vietato in ("segreto@example.com", "Oggetto riservato", "Testo riservato", "rt-1", "at-1"):
        assert vietato not in testo, vietato
    operazioni = [json.loads(r)["operazione"] for r in testo.splitlines()]
    assert operazioni == ["prepara", "approva"], operazioni


def test_rotte_conferma_richiedono_segreto_proprio():
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from gateway_email.app import AutenticazioneBearer, crea_rotte_conferma

    tmp = _tmp()
    transport, _ = _mock_invio()
    gw = _gw_invio(tmp, transport)

    def costruisci(segreto):
        app = Starlette(routes=crea_rotte_conferma(gw, segreto))
        return TestClient(AutenticazioneBearer(app, "bearer-mcp"))

    # Senza segreto configurato: 503, anche con il Bearer MCP.
    cl = costruisci("")
    assert cl.get("/v1/invii/pendenti", headers={"Authorization": "Bearer bearer-mcp"}).status_code == 503
    # Con segreto: il Bearer MCP non basta, serve X-Conferma-Secret.
    cl = costruisci("segreto-conferma")
    assert cl.get("/v1/invii/pendenti", headers={"Authorization": "Bearer bearer-mcp"}).status_code == 401
    assert cl.get("/v1/invii/pendenti", headers={"X-Conferma-Secret": "sbagliato"}).status_code == 401
    assert cl.get("/v1/invii/pendenti", headers={"X-Conferma-Secret": "segreto-conferma"}).status_code == 200


def test_rotte_conferma_sull_app_mcp_reale():
    """Le rotte di conferma vanno aggiunte all'app MCP vera, non solo a un'app di prova."""
    from starlette.testclient import TestClient
    from gateway_email.app import AutenticazioneBearer, crea_mcp_server, crea_rotte_conferma

    tmp = _tmp()
    transport, _ = _mock_invio()
    gw = _gw_invio(tmp, transport)
    app = crea_mcp_server(gw).streamable_http_app()
    app.router.routes.extend(crea_rotte_conferma(gw, "segreto-conferma"))
    cl = TestClient(AutenticazioneBearer(app, "bearer-mcp"))
    assert cl.get("/v1/invii/pendenti", headers={"X-Conferma-Secret": "segreto-conferma"}).status_code == 200
    assert cl.get("/v1/invii/pendenti").status_code == 401
    assert cl.get("/mcp").status_code == 401  # MCP senza Bearer resta chiuso


if __name__ == "__main__":
    prove = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for p in prove:
        p()
        print(f"ok  {p.__name__}")
    print(f"PASS: {len(prove)} prove")
