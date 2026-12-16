"""Test AG-UI senza rete né chiavi: modello finto, sequenza di eventi SSE.

Esecuzione: python tests/test_agui.py
"""
import json
import pathlib
import sys
from typing import AsyncGenerator

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from google.adk.agents import LlmAgent  # noqa: E402
from google.adk.models import BaseLlm, LlmResponse  # noqa: E402
from google.genai import types  # noqa: E402

from hub.agui import build_agui_app  # noqa: E402


class FakeLlm(BaseLlm):
    model: str = "fake"

    async def generate_content_async(self, llm_request, stream: bool = False) -> AsyncGenerator[LlmResponse, None]:
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text="Risposta di prova")]))


RUN_INPUT = {
    "threadId": "t-test", "runId": "r-test",
    "messages": [{"id": "m1", "role": "user", "content": "ciao"}],
    "tools": [], "context": [], "state": {}, "forwardedProps": {},
}


def eventi(client: TestClient) -> list[dict]:
    out = []
    with client.stream("POST", "/agui", json=RUN_INPUT, headers={"Accept": "text/event-stream"}) as r:
        assert r.status_code == 200, r.status_code
        for line in r.iter_lines():
            if line.startswith("data: "):
                out.append(json.loads(line[6:]))
    return out


def test_sequenza_eventi() -> None:
    agent = LlmAgent(name="jarvis_test", model=FakeLlm(), instruction="test")
    client = TestClient(build_agui_app(agent))
    ev = eventi(client)  # una sola esecuzione: la seconda sulla stessa sessione non produce testo
    tipi = [e["type"] for e in ev]
    assert tipi[0] == "RUN_STARTED", tipi
    assert tipi[-1] == "RUN_FINISHED", tipi
    assert "TEXT_MESSAGE_CONTENT" in tipi, tipi
    testo = "".join(e.get("delta", "") for e in ev if e["type"] == "TEXT_MESSAGE_CONTENT")
    assert "Risposta di prova" in testo, testo
    print("  AG-UI: sequenza RUN_STARTED -> testo -> RUN_FINISHED: OK")


if __name__ == "__main__":
    test_sequenza_eventi()
    print("Test AG-UI passati.")
