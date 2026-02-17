"""
Screening API endpoints.

Provides endpoints for CV screening against course eligibility criteria.
All screening results are persisted to the database for audit trail and future reference.
"""

import logging
from typing import Any, Dict, List, Optional
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from modules.screening.core.engine import get_screening_engine
from modules.screening.core.models import CourseInfo, ScreeningResult as ScreeningResultModel
from src.api.v1.dependencies.auth import verify_api_key
from src.api.v1.dependencies.redis_rate_limiter import api_rate_limiter
from src.database.connection import get_session
from src.database.repositories.screening_result_repository import ScreeningResultRepository
from src.database.models.screening_result import EligibilityStatus, ReviewStatus
from shared.utils.llm_config import get_llm_config_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/screening", tags=["screening"])


# ============================================================================
# Database Dependencies
# ============================================================================

async def get_db_session():
    """Dependency to get database session."""
    async with get_session() as session:
        yield session


# ============================================================================
# Helper Functions
# ============================================================================

def _get_llm_info() -> tuple[str, str]:
    """
    Get the current LLM provider and model from config.

    Returns:
        Tuple of (provider_name, model_id) for the screening_agent module.
    """
    try:
        manager = get_llm_config_manager()
        module_config = manager.get_module_config("screening_agent")
        provider = module_config.provider

        # Get the model ID from config
        providers_config = manager.config.get("providers", {})
        provider_config = providers_config.get(provider, {})
        models_config = provider_config.get("models", {})
        model_config = models_config.get(module_config.model_variant, models_config.get("default", {}))
        model_id = model_config.get("model_id", f"{provider}-default")

        return provider, model_id
    except Exception as e:
        logger.warning(f"Failed to get LLM config, using defaults: {e}")
        # Fallback to cost-effective defaults
        return "anthropic", "amazon.nova-lite-v1:0"


def _map_eligibility_to_enum(eligibility_str: str) -> EligibilityStatus:
    """Map string eligibility to database enum."""
    mapping = {
        "eligible": EligibilityStatus.ELIGIBLE,
        "not_eligible": EligibilityStatus.NOT_ELIGIBLE,
        "requires_review": EligibilityStatus.REQUIRES_REVIEW,
    }
    return mapping.get(eligibility_str.lower(), EligibilityStatus.REQUIRES_REVIEW)


# ============================================================================
# Request / Response Models
# ============================================================================

class ScreeningEvaluateRequest(BaseModel):
    """Request body for screening evaluation."""
    document_id: str = Field(description="ID of the extracted CV document")
    course_id: str = Field(description="Course identifier to screen against")


class ScreeningEvaluateResponse(BaseModel):
    """Response wrapper for screening result."""
    status: str = "success"
    data: ScreeningResultModel


class CourseListResponse(BaseModel):
    """Response wrapper for course listing."""
    status: str = "success"
    data: List[CourseInfo]
    total: int


class CourseDetailResponse(BaseModel):
    """Response wrapper for course details."""
    status: str = "success"
    data: Dict[str, Any]


class ScreeningListResponse(BaseModel):
    """Response wrapper for screening result lists."""
    status: str = "success"
    data: List[ScreeningResultModel]
    total: int


# ============================================================================
# Helper Functions
# ============================================================================

def _extract_course_code(course_id: str) -> str:
    """Extract course code from course_id or generate a default."""
    code_map = {
        "securities_investment_fundamentals": "SIF-101",
        "advanced_portfolio_management": "APM-301",
        "regulatory_compliance_certification": "RCC-201",
    }
    return code_map.get(course_id, course_id[:6].upper())


def _db_to_pydantic(db_result: Any) -> ScreeningResultModel:
    """Convert database model to Pydantic model."""
    return ScreeningResultModel(
        screening_id=str(db_result.screening_id),
        document_id=db_result.document_id,
        course_id=db_result.course_id,
        course_name=db_result.course_name,
        candidate_name=db_result.candidate_name or "Unknown",
        eligibility=db_result.eligibility.value,
        overall_score=db_result.overall_score,
        criteria_results=[
            {
                "criterion_name": c.get("criterion_name"),
                "criterion_category": c.get("criterion_category"),
                "status": c.get("status"),
                "required": c.get("required"),
                "requirement": c.get("requirement"),
                "candidate_evidence": c.get("candidate_evidence"),
                "reasoning": c.get("reasoning"),
                "confidence": c.get("confidence"),
            }
            for c in db_result.criteria_results
        ],
        summary=db_result.summary,
        strengths=db_result.strengths or [],
        gaps=db_result.gaps or [],
        recommendation=db_result.recommendation,
        metadata={
            "processing_time_seconds": db_result.processing_time_seconds,
            "workflow_messages": db_result.workflow_messages or [],
            "error": None,
            "review_status": db_result.review_status.value if db_result.review_status else None,
            "reviewed_by": db_result.reviewed_by,
            "reviewed_at": db_result.reviewed_at.isoformat() if db_result.reviewed_at else None,
        },
        created_at=db_result.created_at.isoformat() if db_result.created_at else None,
    )


# ============================================================================
# Main Endpoints
# ============================================================================

@router.post(
    "/evaluate",
    response_model=ScreeningEvaluateResponse,
    status_code=status.HTTP_200_OK,
    summary="Evaluate a CV against course criteria",
)
async def evaluate_cv(
    request: ScreeningEvaluateRequest,
    api_key: str = Depends(verify_api_key),
    _rate_limit: None = Depends(api_rate_limiter),
    session: AsyncSession = Depends(get_db_session),
):
    """
    Evaluate an extracted CV document against a course's eligibility criteria.

    The document must already be uploaded and extracted (document_type=cv).
    Returns a detailed screening result with per-criterion assessment,
    overall score, and recommendation.

    Results are persisted to the database for audit trail and future reference.
    """
    engine = get_screening_engine()
    repo = ScreeningResultRepository(session)

    try:
        # Run screening evaluation
        result = await engine.evaluate(
            document_id=request.document_id,
            course_id=request.course_id,
        )

        # Persist screening result to database
        # Convert Pydantic models to dicts for JSONB storage
        criteria_results_dicts = [
            criterion.model_dump() if hasattr(criterion, 'model_dump') else dict(criterion)
            for criterion in result.criteria_results
        ]

        # Convert eligibility string to lowercase for database ENUM
        # The database expects lowercase values: "eligible", "not_eligible", "requires_review"
        eligibility_str = result.eligibility.lower() if result.eligibility else "requires_review"

        screening_data = {
            "screening_id": result.screening_id,
            "document_id": result.document_id,
            "document_name": result.candidate_name,
            "document_type": "cv",
            "course_id": result.course_id,
            "course_name": result.course_name,
            "course_code": _extract_course_code(result.course_id),
            "candidate_name": result.candidate_name,
            "eligibility": eligibility_str,
            "overall_score": result.overall_score,
            "criteria_results": criteria_results_dicts,
            "summary": result.summary,
            "recommendation": result.recommendation,
            "strengths": result.strengths,
            "gaps": result.gaps,
            "processing_time_seconds": result.metadata.get("processing_time_seconds"),
            "workflow_messages": result.metadata.get("workflow_messages", []),
            "llm_provider": _get_llm_info()[0],
            "llm_model": _get_llm_info()[1],
            "additional_metadata": {},
            "review_status": "pending",
        }

        await repo.create(screening_data)
        logger.info(
            f"Screening result saved: screening_id={result.screening_id}, "
            f"document_id={result.document_id}, course={result.course_id}, "
            f"eligibility={result.eligibility}"
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except KeyError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Screening evaluation failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Screening evaluation failed. Please try again.",
        )

    return ScreeningEvaluateResponse(data=result)


@router.get(
    "/courses",
    response_model=CourseListResponse,
    summary="List available courses",
)
async def list_courses(
    api_key: str = Depends(verify_api_key),
):
    """List all available courses with their eligibility criteria summary."""
    engine = get_screening_engine()

    try:
        courses = engine.list_courses()
    except Exception as e:
        logger.error(f"Failed to list courses: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load courses.",
        )

    return CourseListResponse(data=courses, total=len(courses))


@router.get(
    "/courses/{course_id}",
    response_model=CourseDetailResponse,
    summary="Get course details with full criteria",
)
async def get_course_details(
    course_id: str,
    api_key: str = Depends(verify_api_key),
):
    """Get full course details including all eligibility criteria."""
    engine = get_screening_engine()

    try:
        details = engine.get_course_details(course_id)
    except KeyError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Failed to get course details: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load course details.",
        )

    return CourseDetailResponse(data=details)


# ============================================================================
# Screening History & Retrieval Endpoints
# ============================================================================

@router.get(
    "/results/{screening_id}",
    response_model=ScreeningEvaluateResponse,
    summary="Get a screening result by ID",
)
async def get_screening_result(
    screening_id: str,
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Retrieve a previously generated screening result by screening_id."""
    repo = ScreeningResultRepository(session)

    result = await repo.get_by_screening_id(screening_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Screening result {screening_id} not found",
        )

    return ScreeningEvaluateResponse(data=_db_to_pydantic(result))


@router.get(
    "/results/document/{document_id}",
    response_model=ScreeningListResponse,
    summary="Get screening history for a document",
)
async def get_document_screening_history(
    document_id: str,
    course_id: Optional[str] = Query(None, description="Filter by course"),
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Get all screening results for a specific document, optionally filtered by course."""
    repo = ScreeningResultRepository(session)

    results = await repo.get_by_document_id(document_id, course_id)

    return ScreeningListResponse(
        data=[_db_to_pydantic(r) for r in results],
        total=len(results)
    )


@router.get(
    "/results/course/{course_id}",
    response_model=ScreeningListResponse,
    summary="Get screening results for a course",
)
async def get_course_screening_results(
    course_id: str,
    eligibility: Optional[str] = Query(None, description="Filter by eligibility status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Get screening results for a specific course with optional filters."""
    repo = ScreeningResultRepository(session)

    # Convert string eligibility to enum
    eligibility_enum = None
    if eligibility:
        try:
            eligibility_enum = EligibilityStatus(eligibility)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid eligibility status: {eligibility}",
            )

    results = await repo.get_by_course_id(
        course_id=course_id,
        eligibility=eligibility_enum,
        limit=limit,
        offset=offset
    )

    return ScreeningListResponse(
        data=[_db_to_pydantic(r) for r in results],
        total=len(results)
    )


@router.get(
    "/results/pending",
    response_model=ScreeningListResponse,
    summary="Get screening results pending review",
)
async def get_pending_review(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Get screening results that are pending admin review."""
    repo = ScreeningResultRepository(session)

    results = await repo.get_pending_review(limit=limit, offset=offset)

    return ScreeningListResponse(
        data=[_db_to_pydantic(r) for r in results],
        total=len(results)
    )


@router.post(
    "/results/{screening_id}/review",
    summary="Submit admin review for a screening result",
)
async def submit_screening_review(
    screening_id: str,
    review_status: str = Query(..., description="Review decision: approved, rejected, or overridden"),
    reviewed_by: str = Query(..., description="Admin user ID"),
    review_notes: Optional[str] = Query(None, description="Optional review notes"),
    overridden_eligibility: Optional[str] = Query(None, description="New eligibility if overriding"),
    override_reason: Optional[str] = Query(None, description="Reason for override"),
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """
    Submit admin review for a screening result.

    Use overridden_eligibility to change the eligibility decision.
    """
    repo = ScreeningResultRepository(session)

    # Convert string to enum
    try:
        review_enum = ReviewStatus(review_status)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid review status: {review_status}",
        )

    eligibility_enum = None
    if overridden_eligibility:
        try:
            eligibility_enum = EligibilityStatus(overridden_eligibility)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid eligibility status: {overridden_eligibility}",
            )

    result = await repo.submit_review(
        screening_id=screening_id,
        review_status=review_enum,
        reviewed_by=reviewed_by,
        review_notes=review_notes,
        overridden_eligibility=eligibility_enum,
        override_reason=override_reason
    )

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Screening result {screening_id} not found",
        )

    logger.info(
        f"Screening review submitted: screening_id={screening_id}, "
        f"review_status={review_status}, reviewed_by={reviewed_by}"
    )

    return {"status": "success", "message": "Review submitted successfully"}


@router.get(
    "/analytics",
    summary="Get screening analytics",
)
async def get_screening_analytics(
    course_id: Optional[str] = Query(None, description="Filter by course"),
    start_date: Optional[str] = Query(None, description="Start date (ISO format)"),
    end_date: Optional[str] = Query(None, description="End date (ISO format)"),
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Get analytics statistics for screening results."""
    repo = ScreeningResultRepository(session)

    # Parse dates if provided
    start_dt = None
    end_dt = None
    if start_date:
        try:
            start_dt = datetime.fromisoformat(start_date)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid start_date format. Use ISO format.",
            )
    if end_date:
        try:
            end_dt = datetime.fromisoformat(end_date)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid end_date format. Use ISO format.",
            )

    analytics = await repo.get_analytics(
        course_id=course_id,
        start_date=start_dt,
        end_date=end_dt
    )

    return analytics
