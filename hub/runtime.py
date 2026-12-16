"""Hub: assembla catalogo, approvazioni, scheduler, tool e agente ADK."""
from google.adk.agents import LlmAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .capabilities import make_capability_tools
from .catalog import Catalog
from .config import Settings, make_model
from .dynamic import ApprovalQueue, DynamicToolset, SkillsDynamic, active_snapshot
from .esecuzione import make_esecuzione
from .feedback import Feedback, make_feedback_tools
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
        self.feedback = Feedback(s.data_dir, s.root / "workspace")
        self.esecuzioni = make_esecuzione(Sandbox(), s.data_dir / "esecuzioni", self.approvals)
        self.scheduler = Scheduler(s.data_dir / "schedules.json", s.tz,
                                   self.catalog, self.run_agent, notify)

        self.agent = LlmAgent(
            name="hub",
            model=make_model(s),
            instruction=make_instruction(s.root),
            before_model_callback=self._log_request,
            tools=[
                DynamicToolset(self.catalog, self.approvals),  # capability attivate, ricaricate a caldo
                SkillsDynamic(self.catalog),                   # skill da cartelle, ricaricate a caldo
                *make_schedule_tools(self.scheduler),          # scheduler: sempre disponibile
                *make_memory_tools(s.root),                    # memoria: sempre disponibile
                *make_feedback_tools(self.feedback),           # feedback e proposte: sempre disponibili
                *make_capability_tools(self.catalog, self.approvals),  # run/enable/list capability
                self.esecuzioni.esegui_codice,                 # codice su richiesta: primo uso con approvazione
            ],
        )
        self.runner = Runner(
            agent=self.agent,
            app_name="hub",
            session_service=InMemorySessionService(),
            auto_create_session=True,
        )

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
