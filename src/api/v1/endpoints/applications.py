"""
Applications API endpoints.

Manages CV application workflow: upload, screen, review, approve.
This is the main API for the GIS CV screening system.
"""

import logging
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, BackgroundTasks, Form as FormData
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, or_, and_

from src.api.v1.dependencies.auth import verify_api_key
from src.api.v1.dependencies.redis_rate_limiter import api_rate_limiter
from src.database.connection import get_session
from src.database.repositories.api_document_repository import APIDocumentRepository
from src.database.repositories.screening_result_repository import ScreeningResultRepository
from modules.screening.core.engine import get_screening_engine
from modules.screening.core.models import CourseInfo, ScreeningResult as ScreeningResultModel
from src.api.v1.endpoints.documents import _save_uploaded_file, _parse_document_background
from src.api.config import get_api_settings
from shared.utils.llm_config import get_llm_config_manager

logger = logging.getLogger(__name__)
settings = get_api_settings()

router = APIRouter(prefix="/applications", tags=["applications"])


# ============================================================================
# Database Dependencies
# ============================================================================

async def get_db_session():
    """Dependency to get database session."""
    async with get_session() as session:
        yield session


# ============================================================================
# Request / Response Models
# ============================================================================

class ApplicationStatsResponse(BaseModel):
    """Application statistics for dashboard."""
    new_applications: int
    pending_review: int
    approved_today: int
    total_candidates: int


class ApplicationListItem(BaseModel):
    """Application item in list view."""
    id: str
    candidate_name: str
    course_name: str
    course_code: str
    status: str
    eligibility: Optional[str] = None
    overall_score: Optional[float] = None
    review_status: Optional[str] = None
    created_at: str
    updated_at: str


class ApplicationListResponse(BaseModel):
    """Paginated application list response."""
    data: List[ApplicationListItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class CriterionResultDetail(BaseModel):
    """Detailed criterion result."""
    criterion_name: str
    criterion_category: str
    status: str
    required: bool
    requirement: str
    candidate_evidence: str
    reasoning: str
    confidence: float


class ApplicationDetail(BaseModel):
    """Full application detail."""
    id: str
    document_id: str
    candidate_name: str
    email: Optional[str] = None
    course_id: str
    course_name: str
    course_code: str
    status: str
    eligibility: Optional[str] = None
    overall_score: Optional[float] = None
    criteria_results: List[CriterionResultDetail]
    summary: Optional[str] = None
    strengths: List[str]
    gaps: List[str]
    recommendation: Optional[str] = None
    extracted_cv: Dict[str, Any]
    created_at: str
    updated_at: str
    review_status: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None


class ReviewDecisionRequest(BaseModel):
    """Admin review decision request."""
    decision: str = Field(description="approve, reject, or request_info")
    reason: Optional[str] = None
    override_eligibility: Optional[str] = Field(None, description="Override AI eligibility decision")
    reviewed_by: str = Field(description="Admin user ID")


class BatchReviewRequest(BaseModel):
    """Batch review request."""
    application_ids: List[str]
    decision: str
    reason: Optional[str] = None
    reviewed_by: str


class CreateApplicationResponse(BaseModel):
    """Response after creating application."""
    id: str
    document_id: str
    status: str
    message: str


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


def _sanitize_extracted_fields(fields: dict) -> dict:
    """
    Sanitize extracted document fields for API responses.

    Converts field values that are stored as objects with metadata
    (e.g., {value: "...", source: "...", extraction_method: "..."})
    into plain string values for frontend rendering.

    Args:
        fields: The document.fields dictionary

    Returns:
        Sanitized dictionary with plain string values
    """
    if not fields:
        return {}

    sanitized = {}
    for key, value in fields.items():
        if isinstance(value, dict):
            # Extract the actual value from dict format
            sanitized[key] = value.get("value", value)
        else:
            sanitized[key] = value

    return sanitized


def _extract_field_value(fields: dict, key: str, default=None) -> Any:
    """
    Safely extract a field value from document fields.

    Handles cases where field values are stored as:
    - Plain strings: "value"
    - Dicts with 'value' key: {'value': '...', 'confidence': 0.95}

    Args:
        fields: The document.fields dictionary
        key: The field key to extract
        default: Default value if field not found or invalid

    Returns:
        The extracted value or default
    """
    if not fields:
        return default

    value = fields.get(key)
    if value is None:
        return default

    # Handle dict format with 'value' key
    if isinstance(value, dict):
        return value.get("value", default)

    return value


def _extract_candidate_name(fields: dict) -> str:
    """Extract candidate name from document fields."""
    return _extract_field_value(fields, "candidate_name", "Unknown")


def _generate_application_id() -> str:
    """Generate a unique application ID."""
    return str(uuid4())


def _status_from_screening(
    eligibility: Optional[str],
    review_status: Optional[str] = None
) -> str:
    """Determine application status from screening and review state."""
    # If admin has reviewed, that takes precedence
    if review_status and review_status in ("approved", "rejected", "overridden"):
        return review_status

    # Otherwise, derive status from eligibility
    if eligibility in ("eligible", "not_eligible", "requires_review"):
        return "pending_review"

    return "screened"


# ============================================================================
# Endpoints
# ============================================================================

@router.get(
    "/stats",
    response_model=ApplicationStatsResponse,
    summary="Get application statistics",
)
async def get_application_stats(
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Get statistics for dashboard display."""
    try:
        screening_repo = ScreeningResultRepository(session)

        # Get counts by status
        today = datetime.now().date()
        today_start = datetime.combine(today, datetime.min.time())

        # Count applications by review status
        pending_review = await screening_repo.count_by_review_status("pending")

        # Count new applications (no screening result yet)
        doc_repo = APIDocumentRepository(session)
        new_apps = await doc_repo.count_by_document_type_and_status("cv", "processing") + \
                   await doc_repo.count_by_document_type_and_status("cv", "complete")

        # Count approved today
        approved_today = await screening_repo.count_by_date_range(today_start, datetime.now())

        # Total unique candidates
        total_candidates = await doc_repo.count_by_document_type("cv")

        return ApplicationStatsResponse(
            new_applications=new_apps,
            pending_review=pending_review,
            approved_today=approved_today,
            total_candidates=total_candidates,
        )
    except Exception as e:
        logger.error(f"Failed to get application stats: {e}", exc_info=True)
        # Return zeros on error for demo
        return ApplicationStatsResponse(
            new_applications=0,
            pending_review=0,
            approved_today=0,
            total_candidates=0,
        )


@router.get(
    "/activity",
    summary="Get recent application activity",
)
async def get_recent_activity(
    limit: int = Query(10, ge=1, le=50),
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Get recent application activity for dashboard feed."""
    try:
        screening_repo = ScreeningResultRepository(session)
        results = await screening_repo.get_recent(limit=limit)

        activity = []
        for r in results:
            # Map screening result to activity format
            activity.append({
                "id": str(r.screening_id),
                "candidate_name": r.candidate_name or "Unknown",
                "course_name": r.course_name,
                "status": _status_from_screening(r.eligibility),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            })

        return activity
    except Exception as e:
        logger.error(f"Failed to get recent activity: {e}", exc_info=True)
        return []


@router.get(
    "",
    response_model=ApplicationListResponse,
    summary="List applications with filters",
)
async def list_applications(
    status: Optional[str] = Query(None, description="Filter by status"),
    course_id: Optional[str] = Query(None, description="Filter by course"),
    search: Optional[str] = Query(None, description="Search by candidate name"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """List applications with pagination and filters."""
    screening_repo = ScreeningResultRepository(session)
    doc_repo = APIDocumentRepository(session)

    # Get screening results with filters
    eligibility_filter = None
    review_status_filter = None

    if status == "approved":
        review_status_filter = "approved"
    elif status == "rejected":
        review_status_filter = "rejected"
    elif status == "screened":
        review_status_filter = "pending"  # AI-screened, not admin-reviewed

    # For "new" status, get CV documents that haven't been screened yet
    unscreened_docs = []
    if status == "new":
        # Get all CV documents with complete extraction
        docs, _ = await doc_repo.list_documents(
            document_type="cv",
            extraction_status="complete",
            limit=page_size * 2,  # Get more to filter out screened ones
            offset=0
        )
        # Get all document_ids that have screening results
        screened_doc_ids = set()
        if docs:
            all_screenings = await screening_repo.list_with_filters(limit=10000, offset=0)
            screened_doc_ids = {s.document_id for s in all_screenings}

        # Filter to only unscreened documents
        unscreened_docs = [d for d in docs if d.document_id not in screened_doc_ids]

        # Apply search filter on candidate name for unscreened docs
        if search:
            search_lower = search.lower()
            unscreened_docs = [
                d for d in unscreened_docs
                if d.fields and _extract_candidate_name(d.fields).lower().find(search_lower) != -1
            ]
    elif status == "screened":
        # Get only pending review (AI-screened, not admin-reviewed)
        review_status_filter = "pending"

    screening_results = await screening_repo.list_with_filters(
        course_id=course_id,
        eligibility=eligibility_filter,
        review_status=review_status_filter,
        search=search,
        limit=page_size,
        offset=(page - 1) * page_size,
    )

    # Transform screening results to application format
    # Map "screened" filter to "pending_review" status value for comparison
    status_aliases = {"screened": "pending_review"}
    effective_status = status_aliases.get(status, status) if status else None

    applications = []
    for result in screening_results:
        review_val = result.review_status.value if result.review_status else None
        status_val = _status_from_screening(result.eligibility, review_val)
        # Only add if status matches (or no status filter)
        if not effective_status or effective_status == status_val:
            applications.append({
                "id": str(result.screening_id),
                "candidate_name": result.candidate_name or "Unknown Candidate",
                "course_name": result.course_name,
                "course_code": _extract_course_code(result.course_id),
                "status": status_val,
                "eligibility": result.eligibility,
                "overall_score": result.overall_score,
                "review_status": review_val,
                "created_at": result.created_at.isoformat() if result.created_at else None,
                "updated_at": result.updated_at.isoformat() if result.updated_at else None,
            })

    # Add unscreened documents as "new" applications
    for doc in unscreened_docs[:page_size]:
        candidate_name = _extract_candidate_name(doc.fields) if doc.fields else "Unknown"

        applications.append({
            "id": doc.document_id,  # Use document_id as the application ID for new docs
            "candidate_name": candidate_name,
            "course_name": "Not selected",
            "course_code": "N/A",
            "status": "new",
            "eligibility": None,
            "overall_score": None,
            "review_status": None,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
            "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
        })

    total = len(applications)

    return ApplicationListResponse(
        data=applications,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size,
    )


@router.get(
    "/{application_id}",
    response_model=ApplicationDetail,
    summary="Get application details",
)
async def get_application(
    application_id: str,
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Get detailed information about a single application."""
    screening_repo = ScreeningResultRepository(session)
    doc_repo = APIDocumentRepository(session)

    try:
        # Try to get screening result
        result = await screening_repo.get_by_screening_id(application_id)

        if not result:
            raise HTTPException(status_code=404, detail="Application not found")

        # Get document for extracted CV data
        document = await doc_repo.get_by_document_id(result.document_id)

        extracted_cv = {}
        if document and document.fields:
            extracted_cv = _sanitize_extracted_fields(document.fields)

        # Resolve review_status value for status computation
        review_status_val = result.review_status.value if result.review_status else None

        return ApplicationDetail(
            id=str(result.screening_id),
            document_id=result.document_id,
            candidate_name=result.candidate_name or "Unknown",
            email=_extract_field_value(document.fields, "email") if document else None,
            course_id=result.course_id,
            course_name=result.course_name,
            course_code=_extract_course_code(result.course_id),
            status=_status_from_screening(result.eligibility, review_status_val),
            eligibility=result.eligibility,
            overall_score=result.overall_score,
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
                for c in result.criteria_results
            ],
            summary=result.summary,
            strengths=result.strengths or [],
            gaps=result.gaps or [],
            recommendation=result.recommendation,
            extracted_cv=extracted_cv,
            created_at=result.created_at.isoformat() if result.created_at else None,
            updated_at=result.updated_at.isoformat() if result.updated_at else None,
            review_status=result.review_status.value if result.review_status else None,
            reviewed_by=result.reviewed_by,
            reviewed_at=result.reviewed_at.isoformat() if result.reviewed_at else None,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get application: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get application details")


@router.post(
    "/create",
    response_model=CreateApplicationResponse,
    summary="Create a new application (upload CV and select course)",
)
async def create_application(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    course_id: str = FormData(...),
    candidate_name: Optional[str] = FormData(None),
    email: Optional[str] = FormData(None),
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """
    Create a new CV application.

    This endpoint:
    1. Uploads and parses the CV
    2. Runs screening against the selected course
    3. Returns the application ID for tracking
    """
    try:
        # Validate file
        if not file.filename or not file.filename.lower().endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files are accepted")

        # Generate IDs
        document_id = str(uuid4())
        application_id = str(uuid4())

        # Save file
        file_path = _save_uploaded_file(file, document_id)

        # Create document record
        doc_repo = APIDocumentRepository(session)
        document = await doc_repo.create({
            "document_id": document_id,
            "document_type": "cv",
            "document_name": candidate_name or file.filename or "CV",
            "filename": file.filename,
            "file_path": str(file_path),
            "file_size": 0,  # Will be updated
            "mime_type": "application/pdf",
            "extraction_mode": "open",
            "extraction_status": "processing",
            "fields": {},
            "items": [],
            "blocks": [],
            "doc_metadata": {"email": email} if email else {},
            "items_count": 0,
            "fields_count": 0,
        })

        # Start background processing (extraction + screening)
        background_tasks.add_task(
            _process_application_background,
            application_id=application_id,
            document_id=document_id,
            file_path=file_path,
            course_id=course_id,
            candidate_name=candidate_name,
            email=email,
        )

        logger.info(f"Application created: {application_id}, document: {document_id}, course: {course_id}")

        return CreateApplicationResponse(
            id=application_id,
            document_id=document_id,
            status="processing",
            message="Application submitted successfully. Screening in progress.",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create application: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create application")


async def _process_application_background(
    application_id: str,
    document_id: str,
    file_path,
    course_id: str,
    candidate_name: Optional[str],
    email: Optional[str],
):
    """Background task to process application: extract CV, run screening, save result."""
    try:
        logger.info(f"Processing application: {application_id}")

        # Step 1: Extract CV data
        from src.api.services.document_processing_service import get_processing_service
        processing_service = get_processing_service(use_database=True)

        extraction_result = await processing_service.process_document(
            file_path=file_path,
            document_type="cv",
            extraction_mode="open"
        )

        # Update document with extraction results
        async with get_session() as session:
            doc_repo = APIDocumentRepository(session)

            extraction_status = "complete"
            if extraction_result.get("status") == "failed":
                extraction_status = "failed"
            elif extraction_result.get("status") == "complete":
                extraction_status = "complete"
            else:
                extraction_status = "incomplete"

            await doc_repo.update_extraction_result(
                document_id=document_id,
                fields=extraction_result.get("fields", {}),
                items=extraction_result.get("items", []),
                blocks=extraction_result.get("blocks", []),
                metadata=extraction_result.get("metadata", {}),
                extraction_status=extraction_status,
                raw_provider_response=extraction_result.get("raw_provider_response")
            )

        # Step 2: Run screening
        engine = get_screening_engine()
        screening_result = await engine.evaluate(
            document_id=document_id,
            course_id=course_id,
        )

        # Step 3: Save screening result
        async with get_session() as session:
            screening_repo = ScreeningResultRepository(session)

            criteria_results_dicts = [
                criterion.model_dump() if hasattr(criterion, 'model_dump') else dict(criterion)
                for criterion in screening_result.criteria_results
            ]

            eligibility_str = screening_result.eligibility.lower() if screening_result.eligibility else "requires_review"

            screening_data = {
                "screening_id": application_id,
                "document_id": screening_result.document_id,
                "document_name": screening_result.candidate_name,
                "document_type": "cv",
                "course_id": screening_result.course_id,
                "course_name": screening_result.course_name,
                "course_code": _extract_course_code(screening_result.course_id),
                "candidate_name": candidate_name or screening_result.candidate_name,
                "eligibility": eligibility_str,
                "overall_score": screening_result.overall_score,
                "criteria_results": criteria_results_dicts,
                "summary": screening_result.summary,
                "recommendation": screening_result.recommendation,
                "strengths": screening_result.strengths,
                "gaps": screening_result.gaps,
                "processing_time_seconds": screening_result.metadata.get("processing_time_seconds"),
                "workflow_messages": screening_result.metadata.get("workflow_messages", []),
                "llm_provider": _get_llm_info()[0],
                "llm_model": _get_llm_info()[1],
                "additional_metadata": {},
                "review_status": "pending",
            }

            await screening_repo.create(screening_data)
            logger.info(f"Application processing complete: {application_id}")

    except Exception as e:
        logger.error(f"Failed to process application {application_id}: {e}", exc_info=True)
        # TODO: Update application status to failed


def _extract_course_code(course_id: str) -> str:
    """Extract course code from course_id."""
    code_map = {
        "securities_investment_fundamentals": "SIF-101",
        "advanced_portfolio_management": "APM-301",
        "regulatory_compliance_certification": "RCC-201",
    }
    return code_map.get(course_id, course_id[:6].upper())


@router.post(
    "/{application_id}/review",
    summary="Submit admin review for application",
)
async def review_application(
    application_id: str,
    request: ReviewDecisionRequest,
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Submit admin review decision for an application."""
    screening_repo = ScreeningResultRepository(session)

    # Map decision to ReviewStatus enum
    from src.database.models.screening_result import ReviewStatus
    review_status_map = {
        "approve": ReviewStatus.APPROVED,
        "reject": ReviewStatus.REJECTED,
        "request_info": ReviewStatus.PENDING,
    }

    review_enum = review_status_map.get(request.decision)
    if not review_enum:
        raise HTTPException(status_code=400, detail=f"Invalid decision: {request.decision}")

    eligibility_enum = None
    if request.override_eligibility:
        try:
            from src.database.models.screening_result import EligibilityStatus
            eligibility_enum = EligibilityStatus(request.override_eligibility)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid eligibility: {request.override_eligibility}")

    result = await screening_repo.submit_review(
        screening_id=application_id,
        review_status=review_enum,
        reviewed_by=request.reviewed_by,
        review_notes=request.reason,
        overridden_eligibility=eligibility_enum,
        override_reason=request.reason if eligibility_enum else None
    )

    if not result:
        raise HTTPException(status_code=404, detail=f"Application {application_id} not found")

    logger.info(f"Application review submitted: {application_id}, decision: {request.decision}")

    return {
        "success": True,
        "message": "Review submitted successfully",
        "application_id": application_id,
        "new_status": review_enum.value,
    }


@router.post(
    "/review/batch",
    summary="Submit batch review for multiple applications",
)
async def batch_review_applications(
    request: BatchReviewRequest,
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Submit the same review decision for multiple applications."""
    screening_repo = ScreeningResultRepository(session)

    review_status_map = {
        "approve": "approved",
        "reject": "rejected",
    }

    review_enum = review_status_map.get(request.decision)
    if not review_enum:
        raise HTTPException(status_code=400, detail=f"Invalid batch decision: {request.decision}")

    results = []
    processed = 0
    failed = 0

    for app_id in request.application_ids:
        try:
            result = await screening_repo.submit_review(
                screening_id=app_id,
                review_status=review_enum,
                reviewed_by=request.reviewed_by,
                review_notes=request.reason,
                overridden_eligibility=None,
                override_reason=None
            )
            if result:
                processed += 1
                results.append({"application_id": app_id, "success": True})
            else:
                failed += 1
                results.append({"application_id": app_id, "success": False, "error": "Not found"})
        except Exception as e:
            failed += 1
            results.append({"application_id": app_id, "success": False, "error": str(e)})

    logger.info(f"Batch review complete: {processed} processed, {failed} failed")

    return {
        "success": True,
        "processed": processed,
        "failed": failed,
        "results": results,
    }


@router.delete(
    "/{application_id}",
    summary="Delete an application",
)
async def delete_application(
    application_id: str,
    api_key: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db_session),
):
    """Delete an application and its associated data."""
    screening_repo = ScreeningResultRepository(session)
    doc_repo = APIDocumentRepository(session)

    # Get screening result to find document_id
    screening = await screening_repo.get_by_screening_id(application_id)
    if not screening:
        raise HTTPException(status_code=404, detail="Application not found")

    # Delete screening result
    await screening_repo.delete(application_id)

    # Optionally delete document too
    try:
        await doc_repo.delete(screening.document_id)
    except:
        pass  # Document might not exist or already deleted

    logger.info(f"Application deleted: {application_id}")

    return {"success": True, "message": "Application deleted successfully"}
