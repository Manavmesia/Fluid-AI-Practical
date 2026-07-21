"""FastAPI application exposing POST /agent - the autonomous document agent."""

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from document_generator import build_document
from executor import execute_plan
from models import AgentRequest, AgentResponse
from planner import generate_plan
from utils import get_logger, new_request_id, timer

logger = get_logger("app")

app = FastAPI(
    title="Autonomous Document Agent",
    description=(
        "Accepts a natural language request, autonomously plans an execution "
        "TODO list, executes each task, and produces a polished .docx document."
    ),
    version="1.0.0",
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.warning("Request validation failed: %s", exc.errors())
    return JSONResponse(
        status_code=422,
        content=jsonable_encoder(
            {"status": "error", "detail": "Invalid request", "errors": exc.errors()}
        ),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception while processing request")
    return JSONResponse(
        status_code=500,
        content={"status": "error", "detail": f"Internal agent failure: {exc}"},
    )


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/agent", response_model=AgentResponse)
async def run_agent(payload: AgentRequest) -> AgentResponse:
    request_id = new_request_id()
    logger.info("[%s] New request: %s", request_id, payload.request)

    with timer() as elapsed:
        document_type, tasks, planner_fallback = generate_plan(payload.request)
        logger.info(
            "[%s] Plan ready (doc_type=%s, %d tasks, fallback=%s)",
            request_id, document_type, len(tasks), planner_fallback,
        )

        executed_tasks, full_content, executor_fallback = execute_plan(
            payload.request, document_type, tasks
        )
        logger.info("[%s] Execution complete for %d tasks", request_id, len(executed_tasks))

        document_path = build_document(
            document_type, payload.request, executed_tasks, full_content, request_id
        )
        logger.info("[%s] Document generated at %s", request_id, document_path)

    used_llm_fallback = planner_fallback or executor_fallback

    return AgentResponse(
        status="success",
        request_id=request_id,
        document_type=document_type,
        used_llm_fallback=used_llm_fallback,
        execution_plan=tasks,
        completed_tasks=executed_tasks,
        document_path=document_path,
        elapsed_seconds=elapsed["elapsed_seconds"],
    )
