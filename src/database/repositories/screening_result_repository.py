"""
Repository for Screening Result CRUD operations.

Provides database persistence for CV screening results with
admin review workflow support and version tracking.
"""

from typing import Optional, List, Dict, Any
from sqlalchemy import select, update, delete, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert
from datetime import datetime
from uuid import UUID

from src.database.models.screening_result import (
    ScreeningResult,
    EligibilityStatus,
    ReviewStatus
)
from shared.utils.logger import setup_logger

logger = setup_logger(__name__)


class ScreeningResultRepository:
    """
    Repository for ScreeningResult model operations.

    Provides CRUD operations and specialized queries for screening management.
    Thread-safe and works with async SQLAlchemy sessions.
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize repository with database session.

        Args:
            session: Async SQLAlchemy session
        """
        self.session = session

    # ==========================================================================
    # CRUD Operations
    # ==========================================================================

    async def create(self, screening_data: Dict[str, Any]) -> ScreeningResult:
        """
        Create a new screening result record.

        Args:
            screening_data: Dictionary with screening result fields

        Returns:
            Created ScreeningResult instance
        """
        # Convert string eligibility to Enum if needed
        if "eligibility" in screening_data and isinstance(screening_data["eligibility"], str):
            eligibility_map = {
                "eligible": EligibilityStatus.ELIGIBLE,
                "not_eligible": EligibilityStatus.NOT_ELIGIBLE,
                "requires_review": EligibilityStatus.REQUIRES_REVIEW,
            }
            eligibility_str = screening_data["eligibility"].lower()
            screening_data["eligibility"] = eligibility_map.get(
                eligibility_str, EligibilityStatus.REQUIRES_REVIEW
            )

        # Convert string review_status to Enum if needed
        if "review_status" in screening_data and isinstance(screening_data["review_status"], str):
            review_map = {
                "pending": ReviewStatus.PENDING,
                "approved": ReviewStatus.APPROVED,
                "rejected": ReviewStatus.REJECTED,
                "overridden": ReviewStatus.OVERRIDEN,
            }
            review_str = screening_data["review_status"].lower()
            screening_data["review_status"] = review_map.get(
                review_str, ReviewStatus.PENDING
            )

        screening = ScreeningResult(**screening_data)
        self.session.add(screening)
        await self.session.commit()
        await self.session.refresh(screening)
        logger.info(
            f"Created screening result: screening_id={screening.screening_id}, "
            f"document_id={screening.document_id}, course={screening.course_id}, "
            f"eligibility={screening.eligibility}"
        )
        return screening

    async def get_by_screening_id(self, screening_id: str) -> Optional[ScreeningResult]:
        """
        Get screening result by screening_id.

        Args:
            screening_id: Screening ID (UUID string)

        Returns:
            ScreeningResult if found, None otherwise
        """
        query = select(ScreeningResult).where(
            ScreeningResult.screening_id == screening_id
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_id(self, id: UUID) -> Optional[ScreeningResult]:
        """
        Get screening result by primary key id.

        Args:
            id: Primary key UUID

        Returns:
            ScreeningResult if found, None otherwise
        """
        return await self.session.get(ScreeningResult, id)

    async def update(
        self,
        screening_id: str,
        update_data: Dict[str, Any]
    ) -> Optional[ScreeningResult]:
        """
        Update a screening result.

        Args:
            screening_id: Screening ID (UUID string)
            update_data: Dictionary of fields to update

        Returns:
            Updated ScreeningResult if found, None otherwise
        """
        query = (
            update(ScreeningResult)
            .where(ScreeningResult.screening_id == screening_id)
            .values(**update_data)
            .returning(ScreeningResult)
        )
        result = await self.session.execute(query)
        await self.session.commit()

        screening = result.scalar_one_or_none()
        if screening:
            await self.session.refresh(screening)
            logger.info(f"Updated screening result: {screening_id}")
        return screening

    async def delete(self, screening_id: str) -> bool:
        """
        Delete a screening result (soft delete recommended for audit).

        Args:
            screening_id: Screening ID (UUID string)

        Returns:
            True if deleted, False if not found
        """
        query = select(ScreeningResult).where(
            ScreeningResult.screening_id == screening_id
        )
        result = await self.session.execute(query)
        screening = result.scalar_one_or_none()

        if screening:
            await self.session.delete(screening)
            await self.session.commit()
            logger.info(f"Deleted screening result: {screening_id}")
            return True
        return False

    # ==========================================================================
    # Specialized Queries
    # ==========================================================================

    async def get_by_document_id(
        self,
        document_id: str,
        course_id: Optional[str] = None
    ) -> List[ScreeningResult]:
        """
        Get all screening results for a document.

        Args:
            document_id: Document ID
            course_id: Optional course filter

        Returns:
            List of ScreeningResult, ordered by created_at desc
        """
        query = select(ScreeningResult).where(
            ScreeningResult.document_id == document_id
        )

        if course_id:
            query = query.where(ScreeningResult.course_id == course_id)

        query = query.order_by(ScreeningResult.created_at.desc())

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_by_course_id(
        self,
        course_id: str,
        eligibility: Optional[EligibilityStatus] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[ScreeningResult]:
        """
        Get screening results for a course.

        Args:
            course_id: Course ID
            eligibility: Optional eligibility filter
            limit: Max results
            offset: Pagination offset

        Returns:
            List of ScreeningResult
        """
        query = select(ScreeningResult).where(
            ScreeningResult.course_id == course_id
        )

        if eligibility:
            query = query.where(ScreeningResult.eligibility == eligibility)

        query = query.order_by(ScreeningResult.created_at.desc())
        query = query.limit(limit).offset(offset)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_pending_review(
        self,
        limit: int = 50,
        offset: int = 0
    ) -> List[ScreeningResult]:
        """
        Get screening results pending admin review.

        Args:
            limit: Max results
            offset: Pagination offset

        Returns:
            List of ScreeningResult with review_status=pending
        """
        query = select(ScreeningResult).where(
            ScreeningResult.review_status == ReviewStatus.PENDING
        )
        query = query.order_by(
            ScreeningResult.eligibility == EligibilityStatus.REQUIRES_REVIEW.desc(),
            ScreeningResult.created_at.asc()
        )
        query = query.limit(limit).offset(offset)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def submit_review(
        self,
        screening_id: str,
        review_status: ReviewStatus,
        reviewed_by: str,
        review_notes: Optional[str] = None,
        overridden_eligibility: Optional[EligibilityStatus] = None,
        override_reason: Optional[str] = None
    ) -> Optional[ScreeningResult]:
        """
        Submit admin review for a screening result.

        Args:
            screening_id: Screening ID
            review_status: Review decision
            reviewed_by: Admin user ID
            review_notes: Optional review notes
            overridden_eligibility: Optional new eligibility if overriding
            override_reason: Reason for override

        Returns:
            Updated ScreeningResult if found, None otherwise
        """
        update_data = {
            "review_status": review_status,
            "reviewed_by": reviewed_by,
            "reviewed_at": datetime.utcnow(),
        }

        if review_notes:
            update_data["review_notes"] = review_notes

        if overridden_eligibility:
            update_data["overridden_eligibility"] = overridden_eligibility

        if override_reason:
            update_data["override_reason"] = override_reason

        return await self.update(screening_id, update_data)

    async def get_analytics(
        self,
        course_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Get analytics statistics for screening results.

        Args:
            course_id: Optional course filter
            start_date: Optional start date filter
            end_date: Optional end date filter

        Returns:
            Dictionary with analytics data
        """
        query = select(ScreeningResult)

        if course_id:
            query = query.where(ScreeningResult.course_id == course_id)

        if start_date:
            query = query.where(ScreeningResult.created_at >= start_date)

        if end_date:
            query = query.where(ScreeningResult.created_at <= end_date)

        result = await self.session.execute(query)
        screenings = list(result.scalars().all())

        total = len(screenings)
        eligible = sum(1 for s in screenings if s.eligibility == EligibilityStatus.ELIGIBLE)
        not_eligible = sum(1 for s in screenings if s.eligibility == EligibilityStatus.NOT_ELIGIBLE)
        requires_review = sum(1 for s in screenings if s.eligibility == EligibilityStatus.REQUIRES_REVIEW)

        avg_score = (
            sum(s.overall_score for s in screenings) / total
            if total > 0 else 0
        )

        pending_review = sum(
            1 for s in screenings
            if s.review_status == ReviewStatus.PENDING
        )

        return {
            "total_screenings": total,
            "eligible_count": eligible,
            "not_eligible_count": not_eligible,
            "requires_review_count": requires_review,
            "eligibility_rate": eligible / total if total > 0 else 0,
            "average_score": avg_score,
            "pending_review_count": pending_review,
        }

    async def check_exists(
        self,
        document_id: str,
        course_id: str,
        criteria_version: Optional[str] = None
    ) -> Optional[ScreeningResult]:
        """
        Check if a screening already exists for document+course combination.

        Useful for idempotency - don't re-screen if already done with same criteria.

        Args:
            document_id: Document ID
            course_id: Course ID
            criteria_version: Optional criteria version filter

        Returns:
            Existing ScreeningResult if found, None otherwise
        """
        query = select(ScreeningResult).where(
            and_(
                ScreeningResult.document_id == document_id,
                ScreeningResult.course_id == course_id
            )
        )

        if criteria_version:
            query = query.where(ScreeningResult.criteria_version == criteria_version)

        query = query.order_by(ScreeningResult.created_at.desc()).limit(1)

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_latest_by_document(
        self,
        document_id: str,
        course_id: Optional[str] = None
    ) -> Optional[ScreeningResult]:
        """
        Get the most recent screening for a document.

        Args:
            document_id: Document ID
            course_id: Optional course filter

        Returns:
            Latest ScreeningResult or None
        """
        query = select(ScreeningResult).where(
            ScreeningResult.document_id == document_id
        )

        if course_id:
            query = query.where(ScreeningResult.course_id == course_id)

        query = query.order_by(ScreeningResult.created_at.desc()).limit(1)

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def list_with_filters(
        self,
        course_id: Optional[str] = None,
        eligibility: Optional[str] = None,
        review_status: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[ScreeningResult]:
        """
        List screening results with optional filters.

        Args:
            course_id: Optional course filter
            eligibility: Optional eligibility filter
            review_status: Optional review status filter (pending, approved, rejected, overridden)
            search: Optional candidate name search (case-insensitive)
            limit: Max results
            offset: Pagination offset

        Returns:
            List of ScreeningResult
        """
        query = select(ScreeningResult)

        if course_id:
            query = query.where(ScreeningResult.course_id == course_id)

        if search:
            query = query.where(ScreeningResult.candidate_name.ilike(f"%{search}%"))

        if eligibility:
            eligibility_map = {
                "eligible": EligibilityStatus.ELIGIBLE,
                "not_eligible": EligibilityStatus.NOT_ELIGIBLE,
                "requires_review": EligibilityStatus.REQUIRES_REVIEW,
            }
            eligibility_enum = eligibility_map.get(eligibility)
            if eligibility_enum:
                query = query.where(ScreeningResult.eligibility == eligibility_enum)

        if review_status:
            review_map = {
                "pending": ReviewStatus.PENDING,
                "approved": ReviewStatus.APPROVED,
                "rejected": ReviewStatus.REJECTED,
                "overridden": ReviewStatus.OVERRIDEN,
            }
            review_enum = review_map.get(review_status)
            if review_enum:
                query = query.where(ScreeningResult.review_status == review_enum)

        query = query.order_by(ScreeningResult.created_at.desc())
        query = query.limit(limit).offset(offset)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_recent(self, limit: int = 10) -> List[ScreeningResult]:
        """
        Get recent screening results.

        Args:
            limit: Max results

        Returns:
            List of recent ScreeningResult
        """
        query = select(ScreeningResult).order_by(
            ScreeningResult.created_at.desc()
        ).limit(limit)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def count_by_review_status(self, review_status: str) -> int:
        """
        Count screening results by review status.

        Args:
            review_status: Status to count (pending, approved, rejected, overridden)

        Returns:
            Count of screening results with the given review status
        """
        status_map = {
            "pending": ReviewStatus.PENDING,
            "approved": ReviewStatus.APPROVED,
            "rejected": ReviewStatus.REJECTED,
            "overridden": ReviewStatus.OVERRIDEN,
        }

        status_enum = status_map.get(review_status.lower())
        if not status_enum:
            return 0

        query = select(func.count(ScreeningResult.id)).where(
            ScreeningResult.review_status == status_enum
        )
        result = await self.session.execute(query)
        return result.scalar() or 0

    async def count_by_date_range(
        self,
        start_date: datetime,
        end_date: datetime
    ) -> int:
        """
        Count screening results within a date range.

        Args:
            start_date: Start of date range
            end_date: End of date range

        Returns:
            Count of screening results in the date range
        """
        query = select(func.count(ScreeningResult.id)).where(
            and_(
                ScreeningResult.created_at >= start_date,
                ScreeningResult.created_at <= end_date
            )
        )
        result = await self.session.execute(query)
        return result.scalar() or 0
