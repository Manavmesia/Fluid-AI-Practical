# Autonomous Document Agent

A small autonomous AI agent, exposed as a FastAPI service, that takes a natural-language
request, plans its own execution steps, carries them out, and returns a polished Microsoft
Word (`.docx`) document.

```
POST /agent
{ "request": "..." }
```

## Architecture

```
project/
├── app.py                 FastAPI app, POST /agent, request validation, error handling
├── models.py               Pydantic models (AgentRequest, PlannedTask, ExecutedTask, AgentResponse)
├── config.py                Settings loaded from .env
├── prompts.py                Planner + content-generation prompt templates
├── llm_client.py              Groq wrapper: retry with exponential backoff + fallback
├── planner.py                 LLM-first plan generation with deterministic fallback
├── executor.py                 Sequential task execution, tool selection, content generation
├── tools.py                    Mock tools (CRM lookup, budget estimate, priority classifier)
├── document_generator.py    Assembles the final .docx with python-docx
├── utils.py                   Logging, timing, request ids, filenames
├── tests/test_agent.py        Offline test suite (validation, fallback path, docx, e2e)
├── requirements.txt
├── .env.example
└── outputs/                  Generated documents land here
```

Each module has a single responsibility, matching the assignment's suggested layout.

## Agent Workflow

```
User Request
  → Pydantic validation (empty / too short / non-string) → 422 on failure
  → Planner (LLM): classifies document type + decomposes request into 4-7 tasks, strict JSON
      → on failure/bad JSON after retries: deterministic 6-step fallback plan
  → Executor: for each task, in order
      → keyword-based tool selection (mock CRM lookup / budget estimate / priority classifier)
      → LLM generates the section content (tool output is fed into the prompt when relevant)
      → on failure after retries: deterministic fallback paragraph, task still completes
  → Document Generator: title, original request, one heading + content block per task,
    execution summary table, timestamp footer
  → Response: status, plan, per-task execution results, document path, elapsed time
```

The agent is "autonomous" in that **nothing about the task list or section content is
hardcoded per request** — the LLM decides how many tasks are needed, what they are, and what
each section should say, based purely on the natural-language input.

## Planning Logic (multi-step planning)

`planner.py` prompts the LLM (`prompts.PLANNER_SYSTEM_PROMPT`) to return strict JSON:
a document type classification plus an ordered list of concrete tasks. This plan is generated
**before** any execution begins and is returned verbatim in the API response as
`execution_plan`, so the caller can see the agent's reasoning/TODO list before results.
If the request is ambiguous or missing information, the planner is instructed to add an
explicit "Define assumptions for missing information" task — this is what drives the
Assumptions section in the complex test case below.

## Mandatory Engineering Improvement: Retry & Fallback Logic

`llm_client.call_llm()` wraps every Groq call (both planning and content generation):

- Retries up to `LLM_MAX_RETRIES` (default 3) times on **any** failure — network errors,
  timeouts, empty responses — with exponential backoff (0.5s, 1.5s, 3s).
- Raises `LLMUnavailableError` only once retries are exhausted.
- Callers (`planner.py`, `executor.py`) catch that error (and, in the planner's case, JSON
  parse errors) and fall back to deterministic content instead of failing the request:
  - Planner → a fixed 6-step generic business-document plan.
  - Executor → a clearly-labeled placeholder paragraph per task, plus any mock tool output
    that was already computed.

**Why this improvement**: an agent that is otherwise "autonomous" but returns HTTP 500 the
moment a free-tier LLM rate-limits or times out is not resilient — and free-tier LLM APIs are
exactly the kind of dependency that flakes under demo conditions. Retry + fallback means the
`/agent` endpoint **always returns HTTP 200 with a real document**, whether or not Groq is
reachable, while still clearly reporting `used_llm_fallback: true` so the caller knows quality
may be degraded. This was verified directly: the entire test suite runs with `GROQ_API_KEY`
unset and exercises the fallback path end-to-end (see Testing below).

## Request Validation & Guardrails

`models.AgentRequest` rejects (via a Pydantic validator, surfaced as HTTP 422):
- Non-string `request`
- Empty/whitespace-only `request`
- Requests shorter than 10 characters (not enough to plan against)

A global exception handler in `app.py` catches any unexpected error and returns a structured
HTTP 500 body instead of an unhandled stack trace.

## Installation & Running

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt
copy .env.example .env            # then fill in GROQ_API_KEY (optional — agent works without it)
uvicorn app:app --reload
```

Server runs at `http://127.0.0.1:8000`. Interactive API docs at `/docs`.

## Testing

```bash
pytest tests/ -v
```

The suite runs **fully offline** (no API key required): it forces the retry/fallback path and
asserts the plan, execution, and generated `.docx` are all still produced correctly, alongside
request-validation tests and two full end-to-end `/agent` calls.

## Test Requests

**Simple / standard business request:**
```bash
curl -X POST http://127.0.0.1:8000/agent \
  -H "Content-Type: application/json" \
  -d "{\"request\": \"Create meeting minutes for today's client meeting discussing a new CRM implementation.\"}"
```

**Complex / ambiguous request** (missing budget, timeline, tech stack — the agent must make and
document its own assumptions):
```bash
curl -X POST http://127.0.0.1:8000/agent \
  -H "Content-Type: application/json" \
  -d "{\"request\": \"Prepare a project proposal for building an AI-powered hospital management platform. Budget is unknown, timeline is missing, and technology stack is unspecified. Make reasonable assumptions, include risks, milestones, implementation phases, and executive summary.\"}"
```

Both return a JSON body with `execution_plan`, `completed_tasks`, and `document_path` (the
`.docx` file is written under `outputs/`).

## API Response Shape

```json
{
  "status": "success",
  "request_id": "a1b2c3d4e5f6",
  "document_type": "Business Proposal",
  "used_llm_fallback": false,
  "execution_plan": [{"id": 1, "task": "...", "tool": null}, ...],
  "completed_tasks": [{"id": 1, "task": "...", "tool_used": null, "output_preview": "...", "status": "completed"}, ...],
  "document_path": "outputs/business_proposal_a1b2c3d4e5f6.docx",
  "elapsed_seconds": 4.213
}
```

## Tradeoffs

**Autonomous Planning vs. Deterministic Workflows** — The plan structure (number and nature of
tasks) is fully LLM-driven rather than a fixed pipeline. This gives genuine adaptability across
wildly different document types, at the cost of predictability: the same request can produce a
slightly different task breakdown across runs. The fallback plan exists precisely to bound the
worst case with a deterministic floor, without giving up the LLM-driven ceiling.

**Simplicity vs. Extensibility** — Tool selection in `tools.py` is deliberately simple keyword
matching rather than an LLM function-calling loop, and there's no persistence/database layer.
This keeps the codebase small and auditable for a 60-minute build, at the cost of not scaling
gracefully to dozens of tools or stateful multi-turn conversations — both would need a proper
tool-calling abstraction and session store to grow further.

## Future Improvements

- Real LLM tool-calling (Groq function calling) instead of keyword-based mock tool selection.
- Conversation memory so follow-up requests can amend a previously generated document.
- Streaming progress over WebSocket/SSE so the caller sees each task complete in real time.
- Swap the fixed fallback plan/content for a small local model (e.g. via Ollama) as a second
  tier before falling back to static templates.
