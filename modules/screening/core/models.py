"""
Screening module data models.

Pydantic models for screening results, criterion evaluations,
and course information.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class CriterionResult(BaseModel):
    """Result of evaluating a single criterion against CV data."""

    criterion_name: str = Field(description="Name of the criterion evaluated")
    criterion_category: str = Field(
        description="Category: education, experience, certifications, skills"
    )
    status: str = Field(
        description="matched, not_matched, partially_matched, not_applicable"
    )
    required: bool = Field(description="Whether this criterion is mandatory")
    requirement: str = Field(description="What was required by the course")
    candidate_evidence: str = Field(description="What was found in the CV")
    reasoning: str = Field(description="LLM explanation of the assessment")
    confidence: float = Field(
        ge=0.0, le=1.0, description="Confidence score for this evaluation"
    )


class ScreeningResult(BaseModel):
    """Overall screening result for a CV against a course."""

    screening_id: UUID = Field(default_factory=uuid4)
    document_id: str
    course_id: str
    course_name: str
    candidate_name: str
    eligibility: str = Field(
        description="eligible, not_eligible, requires_review"
    )
    overall_score: float = Field(
        ge=0.0, le=1.0, description="Weighted overall eligibility score"
    )
    criteria_results: List[CriterionResult] = Field(default_factory=list)
    summary: str = Field(description="LLM-generated recommendation summary")
    strengths: List[str] = Field(default_factory=list)
    gaps: List[str] = Field(default_factory=list)
    recommendation: str = Field(description="Final recommendation text")
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class CourseInfo(BaseModel):
    """Course summary for API responses."""

    course_id: str
    name: str
    code: str
    description: str
    criteria_summary: Dict[str, Any] = Field(default_factory=dict)
