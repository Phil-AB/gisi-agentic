"""
LangGraph-based CV screening agent.

Evaluates a candidate's CV against course eligibility criteria
using a multi-step workflow: initialize → evaluate → score → recommend.
"""

import json
import logging
import time
from typing import Any, Dict, List, Optional
from uuid import uuid4

from langgraph.graph import END, StateGraph
from typing_extensions import TypedDict

from modules.screening.core.config_loader import get_screening_config
from modules.screening.core.models import CriterionResult, ScreeningResult
from modules.screening.prompts.screening_prompts import (
    CV_EVALUATION_PROMPT,
    RECOMMENDATION_PROMPT,
)
from shared.utils.llm_config import get_llm_for_module

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# LangGraph State
# ---------------------------------------------------------------------------
class ScreeningState(TypedDict):
    """State for the screening workflow."""

    document_id: str
    course_id: str
    extracted_cv: Dict[str, Any]
    course_criteria: Dict[str, Any]
    course_name: str
    course_code: str
    course_description: str
    candidate_name: str
    criteria_results: List[Dict[str, Any]]
    eligibility: str
    overall_score: float
    summary: str
    strengths: List[str]
    gaps: List[str]
    recommendation: str
    error: Optional[str]
    messages: List[str]
    metadata: Dict[str, Any]


# ---------------------------------------------------------------------------
# Workflow Nodes
# ---------------------------------------------------------------------------
def initialize_node(state: ScreeningState) -> Dict[str, Any]:
    """Validate inputs and prepare data for evaluation."""
    messages = []
    cv_data = state["extracted_cv"]
    course_id = state["course_id"]

    # Validate CV data exists
    if not cv_data:
        return {
            "error": "No extracted CV data provided",
            "messages": ["ERROR: Empty CV data"],
        }

    # Extract candidate name from CV fields
    candidate_name = _extract_field_value(cv_data, "candidate_name") or "Unknown"

    # Load course criteria
    try:
        config_loader = get_screening_config()
        course = config_loader.get_course(course_id)
        criteria = course.get("criteria", {})
    except KeyError as e:
        return {
            "error": str(e),
            "messages": [f"ERROR: {e}"],
        }

    messages.append(
        f"Initialized screening for '{candidate_name}' against "
        f"'{course.get('name', course_id)}'"
    )

    return {
        "candidate_name": candidate_name,
        "course_criteria": criteria,
        "course_name": course.get("name", ""),
        "course_code": course.get("code", ""),
        "course_description": course.get("description", ""),
        "messages": messages,
    }


async def evaluate_criteria_node(state: ScreeningState) -> Dict[str, Any]:
    """Use LLM to evaluate each criterion against CV data."""
    if state.get("error"):
        return {}

    llm = get_llm_for_module("screening_agent")

    prompt_text = CV_EVALUATION_PROMPT.format(
        course_name=state["course_name"],
        course_code=state["course_code"],
        course_description=state["course_description"],
        criteria_json=json.dumps(state["course_criteria"], indent=2),
        cv_data_json=json.dumps(state["extracted_cv"], indent=2),
    )

    try:
        response = await llm.ainvoke(prompt_text)
        content = _extract_content(response)
        parsed = _parse_json_response(content)

        criteria_results = parsed.get("criteria_results", [])
        strengths = parsed.get("strengths", [])
        gaps = parsed.get("gaps", [])

        return {
            "criteria_results": criteria_results,
            "strengths": strengths,
            "gaps": gaps,
            "messages": [
                f"Evaluated {len(criteria_results)} criteria"
            ],
        }
    except Exception as e:
        logger.error(f"Criteria evaluation failed: {e}", exc_info=True)
        return {
            "error": f"LLM evaluation failed: {e}",
            "messages": [f"ERROR: Evaluation failed - {e}"],
        }


def calculate_score_node(state: ScreeningState) -> Dict[str, Any]:
    """Calculate overall eligibility score from criterion results."""
    if state.get("error"):
        return {}

    criteria_results = state.get("criteria_results", [])
    if not criteria_results:
        return {
            "overall_score": 0.0,
            "eligibility": "not_eligible",
            "messages": ["No criteria results to score"],
        }

    config = get_screening_config()
    settings = config.get_screening_settings()
    scoring = settings.get("scoring", {})
    thresholds = settings.get("eligibility_thresholds", {})

    required_weight = scoring.get("required_weight", 0.7)
    preferred_weight = scoring.get("preferred_weight", 0.3)
    eligible_threshold = thresholds.get("eligible", 0.7)
    review_threshold = thresholds.get("requires_review", 0.5)

    # Separate required and optional criteria
    required_scores = []
    optional_scores = []

    for cr in criteria_results:
        score = _status_to_score(cr.get("status", "not_matched"))
        if cr.get("required", False):
            required_scores.append(score)
        else:
            optional_scores.append(score)

    # Calculate weighted average
    required_avg = (
        sum(required_scores) / len(required_scores) if required_scores else 1.0
    )
    optional_avg = (
        sum(optional_scores) / len(optional_scores) if optional_scores else 0.0
    )

    # If there are no required criteria, give all weight to optional
    if not required_scores:
        overall_score = optional_avg
    elif not optional_scores:
        overall_score = required_avg
    else:
        overall_score = (
            required_avg * required_weight + optional_avg * preferred_weight
        )

    # Determine eligibility
    # Hard rule: if any required criterion is not_matched, cap eligibility
    required_fail = any(
        cr.get("required") and cr.get("status") == "not_matched"
        for cr in criteria_results
    )

    if required_fail:
        eligibility = "not_eligible" if overall_score < eligible_threshold else "requires_review"
    elif overall_score >= eligible_threshold:
        eligibility = "eligible"
    elif overall_score >= review_threshold:
        eligibility = "requires_review"
    else:
        eligibility = "not_eligible"

    return {
        "overall_score": round(overall_score, 3),
        "eligibility": eligibility,
        "messages": [
            f"Score: {overall_score:.1%} -> {eligibility}"
        ],
    }


async def generate_recommendation_node(state: ScreeningState) -> Dict[str, Any]:
    """Use LLM to generate a human-readable recommendation."""
    if state.get("error"):
        return {
            "summary": f"Screening failed: {state['error']}",
            "recommendation": "Unable to complete screening due to an error.",
        }

    llm = get_llm_for_module("screening_agent")

    # Format criteria results for prompt
    criteria_text_lines = []
    for cr in state.get("criteria_results", []):
        req = "REQUIRED" if cr.get("required") else "preferred"
        criteria_text_lines.append(
            f"- [{req}] {cr.get('criterion_name', 'N/A')}: "
            f"{cr.get('status', 'N/A')} (confidence: {cr.get('confidence', 0):.0%})\n"
            f"  Reasoning: {cr.get('reasoning', 'N/A')}"
        )

    strengths_text = "\n".join(
        f"- {s}" for s in state.get("strengths", [])
    ) or "- None identified"
    gaps_text = "\n".join(
        f"- {g}" for g in state.get("gaps", [])
    ) or "- None identified"

    prompt_text = RECOMMENDATION_PROMPT.format(
        course_name=state["course_name"],
        course_code=state["course_code"],
        candidate_name=state["candidate_name"],
        overall_score=state.get("overall_score", 0.0),
        eligibility=state.get("eligibility", "unknown"),
        criteria_results_text="\n".join(criteria_text_lines),
        strengths_text=strengths_text,
        gaps_text=gaps_text,
    )

    try:
        response = await llm.ainvoke(prompt_text)
        content = _extract_content(response)
        parsed = _parse_json_response(content)

        return {
            "summary": parsed.get("summary", ""),
            "recommendation": parsed.get("recommendation", ""),
            "messages": ["Generated recommendation"],
        }
    except Exception as e:
        logger.error(f"Recommendation generation failed: {e}", exc_info=True)
        return {
            "summary": f"Candidate scored {state.get('overall_score', 0):.0%} — {state.get('eligibility', 'unknown')}.",
            "recommendation": "Automated recommendation could not be generated. Please review the criteria results manually.",
            "messages": [f"WARNING: Recommendation generation failed - {e}"],
        }


# ---------------------------------------------------------------------------
# Workflow Builder
# ---------------------------------------------------------------------------
class ScreeningAgent:
    """LangGraph screening workflow."""

    def __init__(self):
        self._app = self._build_graph().compile()

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(ScreeningState)

        graph.add_node("initialize", initialize_node)
        graph.add_node("evaluate_criteria", evaluate_criteria_node)
        graph.add_node("calculate_score", calculate_score_node)
        graph.add_node("generate_recommendation", generate_recommendation_node)

        graph.set_entry_point("initialize")
        graph.add_edge("initialize", "evaluate_criteria")
        graph.add_edge("evaluate_criteria", "calculate_score")
        graph.add_edge("calculate_score", "generate_recommendation")
        graph.add_edge("generate_recommendation", END)

        return graph

    async def run_screening(
        self,
        document_id: str,
        course_id: str,
        cv_data: Dict[str, Any],
    ) -> ScreeningResult:
        """Run the full screening workflow and return a ScreeningResult."""
        start_time = time.time()

        initial_state: ScreeningState = {
            "document_id": document_id,
            "course_id": course_id,
            "extracted_cv": cv_data,
            "course_criteria": {},
            "course_name": "",
            "course_code": "",
            "course_description": "",
            "candidate_name": "",
            "criteria_results": [],
            "eligibility": "not_eligible",
            "overall_score": 0.0,
            "summary": "",
            "strengths": [],
            "gaps": [],
            "recommendation": "",
            "error": None,
            "messages": [],
            "metadata": {},
        }

        final_state = await self._app.ainvoke(initial_state)
        elapsed = time.time() - start_time

        # Build criterion result models
        criteria_models = [
            CriterionResult(**cr) for cr in final_state.get("criteria_results", [])
        ]

        return ScreeningResult(
            screening_id=uuid4(),
            document_id=document_id,
            course_id=course_id,
            course_name=final_state.get("course_name", ""),
            candidate_name=final_state.get("candidate_name", "Unknown"),
            eligibility=final_state.get("eligibility", "not_eligible"),
            overall_score=final_state.get("overall_score", 0.0),
            criteria_results=criteria_models,
            summary=final_state.get("summary", ""),
            strengths=final_state.get("strengths", []),
            gaps=final_state.get("gaps", []),
            recommendation=final_state.get("recommendation", ""),
            metadata={
                "processing_time_seconds": round(elapsed, 2),
                "workflow_messages": final_state.get("messages", []),
                "error": final_state.get("error"),
            },
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _extract_field_value(fields: Dict[str, Any], key: str) -> Optional[str]:
    """Extract a value from nested field structures.

    Fields can be stored as plain values or as dicts with a 'value' key.
    """
    val = fields.get(key)
    if val is None:
        return None
    if isinstance(val, dict):
        return val.get("value")
    return str(val)


def _extract_content(response: Any) -> str:
    """Extract text content from an LLM response."""
    if hasattr(response, "content"):
        return response.content
    return str(response)


def _parse_json_response(text: str) -> Dict[str, Any]:
    """Parse JSON from LLM response, handling markdown code blocks."""
    cleaned = text.strip()

    # Strip markdown code fences
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        # Remove first and last lines (fences)
        lines = [l for l in lines if not l.strip().startswith("```")]
        cleaned = "\n".join(lines)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Try to find JSON object in the text
        start = cleaned.find("{")
        end = cleaned.rfind("}") + 1
        if start != -1 and end > start:
            return json.loads(cleaned[start:end])
        logger.error(f"Failed to parse JSON from LLM response: {text[:200]}")
        return {}


def _status_to_score(status: str) -> float:
    """Convert a criterion status to a numeric score."""
    return {
        "matched": 1.0,
        "partially_matched": 0.5,
        "not_matched": 0.0,
        "not_applicable": 0.5,
    }.get(status, 0.0)


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------
_screening_agent_instance: Optional[ScreeningAgent] = None


def get_screening_agent() -> ScreeningAgent:
    """Get singleton ScreeningAgent instance."""
    global _screening_agent_instance
    if _screening_agent_instance is None:
        _screening_agent_instance = ScreeningAgent()
    return _screening_agent_instance
