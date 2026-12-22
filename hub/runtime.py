"""Hub: assembla catalogo, approvazioni, scheduler, tool e agente ADK."""
from google.adk.agents import LlmAgent
from google.adk.models import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .capabilities import make_capability_tools
from .catalog import Catalog
from .config import Settings, make_model
from .conversazioni import Conversazioni, make_conversazioni_tools
from .catalog import BUILTIN_SKILLS
from .skill_proposte import SkillProposte, make_skill_tools
from .dynamic import ApprovalQueue, DynamicToolset, SkillsDynamic, active_snapshot
from .esecuzione import make_esecuzione
from .feedback import Feedback, carica_limiti, make_feedback_tools
from .impegni import Impegni, make_impegni_tools
from .invio_email import InvioEmail
from .whatsapp_archivio import make_whatsapp_tools
from .sandbox import Sandbox
from .memory import make_instruction, make_memory_tools
from .notify import notify
from .scheduler import Scheduler, make_schedule_tools
from .trace import Trace


class Hub:
    def __init__(self, s: Settings, trace: Trace | None = None):
        self.settings = s
        self.trace = trace
        self.catalog = Catalog(s.root)
        self.approvals = ApprovalQueue()
        self.feedback = Feedback(s.data_dir, s.root / "workspace", limiti=carica_limiti(s.root))
        self.conversazioni = Conversazioni(s.data_dir / "conversazioni.db")
        self.skill_proposte = SkillProposte(s.data_dir, s.root / "skills", BUILTIN_SKILLS)
        self.esecuzioni = make_esecuzione(
            Sandbox(), s.data_dir / "esecuzioni", self.approvals,
            input_dir=s.data_dir / "esecuzioni" / "input",   # file che l'utente mette qui
            log_path=s.logs_dir / "esecuzioni.jsonl")
        self.scheduler = Scheduler(s.data_dir / "schedules.json", s.tz,
                                   self.catalog, self.run_agent, notify)
        self.impegni = Impegni(s.data_dir, self.scheduler)
        self.invio_email = InvioEmail()  # conferme degli invii email, via gateway

        self.agent = LlmAgent(
            name="hub",
            model=make_model(s),
            instruction=make_instruction(s.root),
            before_agent_callback=self._registra_utente,
            before_model_callback=self._comando_callback,
            after_model_callback=self._registra_risposta,
            tools=[
                DynamicToolset(self.catalog, self.approvals),  # capability attivate, ricaricate a caldo
                SkillsDynamic(self.catalog),                   # skill da cartelle, ricaricate a caldo
                *make_schedule_tools(self.scheduler),          # scheduler: sempre disponibile
                *make_memory_tools(s.root, s.data_dir / "memoria_indice.db"),  # memoria: sempre disponibile
                *make_feedback_tools(self.feedback),           # feedback e proposte: sempre disponibili
                *make_capability_tools(self.catalog, self.approvals),  # run/enable/list capability
                self.esecuzioni.esegui_codice,                 # codice su richiesta: approvazione per sessione
                self.esecuzioni.elenca_input,                  # file disponibili per lo script
                *make_conversazioni_tools(self.conversazioni),  # ricerca nelle conversazioni passate
                *make_skill_tools(self.skill_proposte),        # proposte di skill, approvate dall'utente
                *make_impegni_tools(self.impegni),             # impegni con data, confermati dall'utente
                *make_whatsapp_tools(s.data_dir / "whatsapp" / "inbox.jsonl"),  # archivio WhatsApp: sola lettura
            ],
        )
        self.runner = Runner(
            agent=self.agent,
            app_name="hub",
            session_service=InMemorySessionService(),
            auto_create_session=True,
        )

    @staticmethod
    def _sessione(callback_context) -> str:
        try:
            return callback_context.session.id
        except AttributeError:
            return "default"

    def _registra_utente(self, callback_context):
        """Una volta per turno: salva il messaggio dell'utente (i comandi di controllo esclusi)."""
        contenuto = callback_context.user_content
        testo = "".join(p.text or "" for p in (contenuto.parts or [])) if contenuto else ""
        if testo.strip() and not testo.lstrip().startswith("/"):
            self.conversazioni.registra(self._sessione(callback_context), "user", testo)
        return None

    def _registra_risposta(self, callback_context, llm_response):
        """Salva la risposta finale del modello: quella senza chiamate a tool e non parziale."""
        if getattr(llm_response, "partial", False) or not llm_response.content:
            return None
        parti = llm_response.content.parts or []
        if any(getattr(p, "function_call", None) for p in parti):
            return None
        testo = "".join(p.text or "" for p in parti if p.text and not getattr(p, "thought", False))
        if testo.strip():
            self.conversazioni.registra(self._sessione(callback_context), "assistant", testo)
        return None

    async def comando(self, testo: str) -> str | None:
        """Comandi di controllo (approvazioni): li esegue l'hub, non il modello.
        Restituisce None se il testo non è un comando."""
        parti = testo.strip().split(maxsplit=1)
        if not parti:
            return None
        cmd, arg = parti[0], (parti[1].strip() if len(parti) == 2 else "")
        if cmd == "/approva":
            return await self.approvals.approve(arg) if arg else "uso: /approva <id>"
        if cmd == "/annulla":
            return self.approvals.annulla(arg) if arg else "uso: /annulla <id>"
        if cmd == "/pendenti":
            if not self.approvals.pending:
                return "nessuna azione in attesa"
            righe = []
            for v in self.approvals.summary():
                a = v["argomenti"]
                if v["tool"] == "esegui_codice":
                    from .esecuzione import anteprima
                    righe.append(f"- {v['id']} esegui_codice: {a.get('descrizione') or '(nessuna descrizione)'}\n"
                                 f"{anteprima(a.get('codice', ''))}")
                else:
                    righe.append(f"- {v['id']} {v['tool']}: {a}")
            return "\n".join(righe)
        if cmd == "/revoca":
            return self.esecuzioni.revoca()
        if cmd == "/skill-pendenti":
            p = self.skill_proposte.pendenti()
            return "\n".join(f"- {x['id']} {x['nome']}: {x['descrizione']}" for x in p) or "nessuna skill in attesa"
        if cmd == "/skill-accetta":
            return self.skill_proposte.accetta(arg) if arg else "uso: /skill-accetta <id>"
        if cmd == "/skill-rifiuta":
            return self.skill_proposte.rifiuta(arg) if arg else "uso: /skill-rifiuta <id>"
        if cmd == "/impegni-pendenti":
            p = self.impegni.pendenti()
            return "\n".join(f"- {x['id']} {x['data']} {x['orario']}: {x['testo']}" for x in p) or "nessun impegno in attesa"
        if cmd == "/impegno-accetta":
            return self.impegni.accetta(arg) if arg else "uso: /impegno-accetta <id>"
        if cmd == "/impegno-rifiuta":
            return self.impegni.rifiuta(arg) if arg else "uso: /impegno-rifiuta <id>"
        if cmd == "/invio-pendenti":
            return await self.invio_email.pendenti()
        if cmd == "/invio-accetta":
            parti_arg = arg.split()
            if len(parti_arg) != 2:
                return "uso: /invio-accetta <id> <prefisso dell'anteprima>"
            return await self.invio_email.accetta(parti_arg[0], parti_arg[1])
        if cmd == "/invio-rifiuta":
            return await self.invio_email.rifiuta(arg) if arg else "uso: /invio-rifiuta <id>"
        return None

    async def _comando_callback(self, callback_context, llm_request):
        """Prima del modello: se l'ultimo messaggio dell'utente è un comando, risponde lui."""
        self._log_request(callback_context, llm_request)  # trace delle richieste al modello
        testo = None
        for c in reversed(llm_request.contents or []):
            if c.role == "user" and c.parts and any(p.text for p in c.parts):
                testo = "".join(p.text or "" for p in c.parts)
                break
        if not testo or not testo.lstrip().startswith("/"):
            return None
        risposta = await self.comando(testo)
        if risposta is None:
            return None
        return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=risposta)]))

    def _log_request(self, callback_context, llm_request):
        """Prima di ogni richiesta al modello: quali tool vede davvero + attivazioni correnti."""
        if self.trace:
            names = [fd.name for t in (llm_request.config.tools or [])
                     for fd in (t.function_declarations or [])]
            self.trace.log("llm_request", tools=names, attive=active_snapshot())
        return None  # None = nessuna risposta sostitutiva, la richiesta prosegue

    async def start(self) -> None:
        await self.catalog.refresh()
        self.scheduler.start()

    async def ask(self, session_id: str, text: str) -> str:
        return await self._run(session_id, text)

    async def run_agent(self, prompt: str, session_id: str) -> str:
        return await self._run(session_id, prompt)

    async def _run(self, session_id: str, text: str) -> str:
        msg = types.Content(role="user", parts=[types.Part(text=text)])
        reply = ""
        t = self.trace
        if t:
            t.log("input", session=session_id, text=text)
        try:
            async for ev in self.runner.run_async(user_id="me", session_id=session_id, new_message=msg):
                if t:
                    # evento ADK completo: testo, function_call, function_response, errori, usage
                    t.log("adk_event", session=session_id,
                          event=ev.model_dump(mode="json", exclude_none=True))
                if ev.is_final_response() and ev.content and ev.content.parts:
                    # esclude i passaggi di ragionamento (thought=True): non sono la risposta
                    reply = "".join(p.text or "" for p in ev.content.parts
                                    if not getattr(p, "thought", False))
        except Exception as e:
            if t:
                t.exception(f"run session={session_id}", e)
            raise
        if t:
            t.log("output", session=session_id, reply=reply)
        return reply
