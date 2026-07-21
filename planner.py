"""Planner: turns a natural-language request into a document type + task list.

LLM-first: asks the model to classify the document type and decompose the
request into an execution plan as strict JSON. If the LLM is unavailable or
returns unparsable JSON after retries, falls back to a deterministic generic
plan so the agent always has something to execute against.
"""

import json
from typing import Tuple

from llm_client import LLMUnavailableError, call_llm
from models import PlannedTask
from prompts import PLANNER_SYSTEM_PROMPT, PLANNER_USER_TEMPLATE
from utils import get_logger

logger = get_logger("planner")

ALLOWED_DOC_TYPES = {
    "Business Proposal",
    "Meeting Minutes",
    "Project Plan",
    "Business Report",
    "Technical Design",
    "SOP",
    "Product Specification",
    "Implementation Strategy",
}

_FALLBACK_DOC_TYPE = "Business Report"

_FALLBACK_TASKS = [
    {"id": 1, "task": "Understand and restate the user's request"},
    {"id": 2, "task": "Define assumptions for missing information"},
    {"id": 3, "task": "Draft executive summary"},
    {"id": 4, "task": "Draft core content and key details"},
    {"id": 5, "task": "Identify risks and considerations"},
    {"id": 6, "task": "Write conclusion and next steps"},
]


def _strip_json_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        stripped = "\n".join(lines)
    return stripped.strip()


def _parse_plan_json(raw: str) -> Tuple[str, list[PlannedTask]]:
    parsed = json.loads(_strip_json_fences(raw))
    doc_type = parsed.get("document_type", _FALLBACK_DOC_TYPE)
    if doc_type not in ALLOWED_DOC_TYPES:
        doc_type = _FALLBACK_DOC_TYPE

    raw_tasks = parsed.get("tasks")
    if not raw_tasks or not isinstance(raw_tasks, list):
        raise ValueError("Planner JSON missing non-empty 'tasks' list")

    tasks = [
        PlannedTask(id=int(item["id"]), task=str(item["task"]))
        for item in raw_tasks
    ]
    if not tasks:
        raise ValueError("Planner JSON produced zero tasks")
    return doc_type, tasks


def _fallback_plan() -> Tuple[str, list[PlannedTask]]:
    logger.warning("Falling back to deterministic template plan")
    return _FALLBACK_DOC_TYPE, [PlannedTask(**item) for item in _FALLBACK_TASKS]


def generate_plan(request: str) -> Tuple[str, list[PlannedTask], bool]:
    """Returns (document_type, tasks, used_fallback)."""
    try:
        raw = call_llm(
            PLANNER_SYSTEM_PROMPT,
            PLANNER_USER_TEMPLATE.format(request=request),
            temperature=0.2,
        )
        doc_type, tasks = _parse_plan_json(raw)
        logger.info("Planner produced %d tasks for doc_type=%s", len(tasks), doc_type)
        return doc_type, tasks, False
    except LLMUnavailableError as exc:
        logger.error("Planner LLM unavailable: %s", exc)
    except (json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        logger.error("Planner LLM returned unusable JSON: %s", exc)

    doc_type, tasks = _fallback_plan()
    return doc_type, tasks, True
