"""
SQLAlchemy model for screening results storage.

Production-grade persistence for CV screening results with
audit trail, version tracking, and admin review workflow support.
"""

from sqlalchemy import Column, String, Integer, DateTime, Text, Float, TIMESTAMP, Boolean, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from datetime import datetime
from enum import Enum
import uuid

from src.database.connection import Base


class EligibilityStatus(str, Enum):
    """Eligibility status enumeration."""
    ELIGIBLE = "eligible"
    NOT_ELIGIBLE = "not_eligible"
    REQUIRES_REVIEW = "requires_review"


class ReviewStatus(str, Enum):
    """Admin review status enumeration."""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    OVERRIDEN = "overridden"


class ScreeningResult(Base):
    """
    Model for storing CV screening results.

    Captures the complete screening evaluation including:
    - Course eligibility determination
    - Per-criterion assessment
    - AI-generated recommendations
    - Admin review workflow
    - Version tracking for criteria changes
    """

    __tablename__ = "screening_results"

    # Primary key
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Screening identification (business key for idempotency)
    screening_id = Column(UUID(as_uuid=True), unique=True, nullable=False, index=True, default=uuid.uuid4)

    # Document reference (many-to-one: one document can have multiple screenings)
    document_id = Column(String(100), nullable=False, index=True)

    # Denormalized document info for queries without joining
    document_name = Column(String(255))
    document_type = Column(String(100))

    # Course information
    course_id = Column(String(100), nullable=False, index=True)
    course_name = Column(String(255), nullable=False)
    course_code = Column(String(50))

    # Candidate information (extracted from CV)
    candidate_name = Column(String(255))

    # Screening decision
    eligibility = Column(
        SQLEnum(EligibilityStatus, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        index=True
    )
    overall_score = Column(Float, nullable=False, index=True)

    # Detailed results (JSONB for structure and querying)
    criteria_results = Column(JSONB, nullable=False, default=list)  # Per-criterion assessment

    # AI-generated outputs
    summary = Column(Text)  # AI-generated summary
    recommendation = Column(Text)  # AI-generated recommendation

    # Strengths and gaps (for quick display)
    strengths = Column(JSONB, default=list)
    gaps = Column(JSONB, default=list)

    # Version tracking
    criteria_version = Column(String(50))  # Track which version of criteria was used
    algorithm_version = Column(String(50), default="1.0")  # Track screening algorithm version

    # Admin review workflow
    review_status = Column(
        SQLEnum(ReviewStatus, values_callable=lambda x: [e.value for e in x]),
        default=ReviewStatus.PENDING,
        index=True
    )
    reviewed_by = Column(String(100))  # Admin user ID
    reviewed_at = Column(TIMESTAMP(timezone=True))
    review_notes = Column(Text)
    overridden_eligibility = Column(SQLEnum(EligibilityStatus, values_callable=lambda x: [e.value for e in x]))  # If admin overrides
    override_reason = Column(Text)

    # Processing metadata
    processing_time_seconds = Column(Float)
    workflow_messages = Column(JSONB, default=list)  # Workflow execution messages

    # LLM metadata
    llm_provider = Column(String(50))  # e.g., "google", "anthropic"
    llm_model = Column(String(100))  # e.g., "gemini-2.5-pro"

    # Additional metadata (extensible)
    additional_metadata = Column(JSONB, default=dict)

    # Timestamps
    created_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True
    )
    updated_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    def __repr__(self):
        return (
            f"<ScreeningResult("
            f"screening_id={self.screening_id}, "
            f"document_id={self.document_id}, "
            f"course={self.course_code}, "
            f"eligibility={self.eligibility}, "
            f"score={self.overall_score}"
            f")>"
        )
