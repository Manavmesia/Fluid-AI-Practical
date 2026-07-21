"""Mock tools the executor can invoke while performing a task.

Tool selection is decided per-task by simple keyword matching against the task
description, giving the executor a lightweight "which tool should I use for
this step" decision rather than always going straight to the LLM.
"""

from datetime import date
from typing import Optional


def mock_lookup_client_info(context: str) -> str:
    """Pretend CRM lookup returning mock client/stakeholder data."""
    return (
        "Client: Meridian Health Group | Primary contact: Priya Nair (VP Operations) | "
        "Relationship stage: Active evaluation | Last interaction: "
        f"{date.today().isoformat()}"
    )


def mock_estimate_budget(context: str) -> str:
    """Pretend budgeting tool returning a mock cost estimate."""
    return (
        "Estimated budget range: $180,000 - $260,000 (illustrative, based on comparable "
        "engagements of similar scope). Breakdown: 45% engineering, 20% infrastructure, "
        "15% QA/compliance, 10% project management, 10% contingency."
    )


def mock_classify_priority(context: str) -> str:
    """Pretend prioritization tool returning a mock risk/priority tag."""
    return "Priority: High | Risk level: Medium | Recommended review cadence: Weekly"


_TOOL_KEYWORDS = {
    mock_lookup_client_info: ("client", "stakeholder", "customer", "attendee", "meeting"),
    mock_estimate_budget: ("budget", "cost", "pricing", "financial"),
    mock_classify_priority: ("risk", "priority", "milestone", "timeline"),
}


def select_tool(task_description: str) -> Optional[str]:
    """Decide which mock tool (if any) applies to a task, by keyword match."""
    lowered = task_description.lower()
    for tool_fn, keywords in _TOOL_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return tool_fn.__name__
    return None


def run_tool(tool_name: str, context: str) -> str:
    registry = {fn.__name__: fn for fn in _TOOL_KEYWORDS}
    tool_fn = registry.get(tool_name)
    if tool_fn is None:
        raise ValueError(f"Unknown tool: {tool_name}")
    return tool_fn(context)
