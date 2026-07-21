"""Tests for the autonomous document agent.

Runs entirely offline: no GROQ_API_KEY is set, so every LLM call exhausts
its retries immediately and falls back to deterministic content. This
exercises exactly the retry & fallback logic that is the assignment's
mandatory engineering improvement, without requiring network access.
"""

import os

os.environ["GROQ_API_KEY"] = ""
os.environ["LLM_MAX_RETRIES"] = "1"  # skip backoff sleeps in tests
os.environ["OUTPUT_DIR"] = "outputs_test"

import shutil

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app import app
from llm_client import LLMUnavailableError, call_llm
from planner import generate_plan
from executor import execute_plan
from document_generator import build_document

client = TestClient(app)


@pytest.fixture(autouse=True, scope="module")
def cleanup_output_dir():
    yield
    shutil.rmtree("outputs_test", ignore_errors=True)


def test_call_llm_raises_when_no_api_key():
    with pytest.raises(LLMUnavailableError):
        call_llm("system", "user")


def test_planner_falls_back_without_api_key():
    doc_type, tasks, used_fallback = generate_plan(
        "Create meeting minutes for today's client meeting about a new CRM implementation."
    )
    assert used_fallback is True
    assert doc_type
    assert len(tasks) >= 4
    assert any("assumption" in t.task.lower() for t in tasks)


def test_executor_falls_back_without_api_key():
    doc_type, tasks, _ = generate_plan("Prepare a short project status update.")
    executed, full_content, used_fallback = execute_plan(
        "Prepare a short project status update.", doc_type, tasks
    )
    assert used_fallback is True
    assert len(executed) == len(tasks)
    assert all(t.id in full_content for t in tasks)
    assert all(e.status == "completed_with_fallback" for e in executed)


def test_document_generation_produces_valid_docx(tmp_path):
    doc_type, tasks, _ = generate_plan("Draft a one-page SOP for password resets.")
    executed, full_content, _ = execute_plan(
        "Draft a one-page SOP for password resets.", doc_type, tasks
    )
    path = build_document(doc_type, "Draft a one-page SOP for password resets.", executed, full_content, "testid123")
    assert os.path.exists(path)

    document = Document(path)
    assert len(document.paragraphs) > 0
    headings = [p.text for p in document.paragraphs if p.style.name.startswith("Heading")]
    assert any(task.task in headings for task in tasks)


def test_agent_endpoint_rejects_empty_request():
    response = client.post("/agent", json={"request": ""})
    assert response.status_code == 422


def test_agent_endpoint_rejects_too_short_request():
    response = client.post("/agent", json={"request": "hi"})
    assert response.status_code == 422


def test_agent_endpoint_rejects_missing_field():
    response = client.post("/agent", json={})
    assert response.status_code == 422


def test_agent_endpoint_simple_request_end_to_end():
    response = client.post(
        "/agent",
        json={
            "request": "Create meeting minutes for today's client meeting discussing a new CRM implementation."
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["used_llm_fallback"] is True
    assert len(body["execution_plan"]) >= 4
    assert len(body["completed_tasks"]) == len(body["execution_plan"])
    assert os.path.exists(body["document_path"])


def test_agent_endpoint_complex_ambiguous_request_end_to_end():
    response = client.post(
        "/agent",
        json={
            "request": (
                "Prepare a project proposal for building an AI-powered hospital management "
                "platform. Budget is unknown, timeline is missing, and technology stack is "
                "unspecified. Make reasonable assumptions, include risks, milestones, "
                "implementation phases, and executive summary."
            )
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert any("assumption" in t["task"].lower() for t in body["execution_plan"])
    assert os.path.exists(body["document_path"])
