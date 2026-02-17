"""
Screening engine — main orchestrator.

Coordinates document retrieval, config loading, and agent execution
for CV screening against course criteria.
"""

import logging
from typing import Any, Dict, List, Optional

from modules.screening.agents.screening_agent import get_screening_agent
from modules.screening.core.config_loader import get_screening_config
from modules.screening.core.models import CourseInfo, ScreeningResult
from src.database.connection import get_session
from src.database.repositories.api_document_repository import (
    APIDocumentRepository,
)

logger = logging.getLogger(__name__)


class ScreeningEngine:
    """Main orchestrator for CV screening operations."""

    def __init__(self):
        self._config = get_screening_config()
        self._agent = get_screening_agent()

    async def evaluate(
        self,
        document_id: str,
        course_id: str,
    ) -> ScreeningResult:
        """Evaluate a CV document against course criteria.

        Args:
            document_id: The document_id of an extracted CV in the database.
            course_id: The course identifier from screening config.

        Returns:
            ScreeningResult with detailed criterion assessments.

        Raises:
            ValueError: If document not found or not extracted.
            KeyError: If course_id not found in config.
        """
        # 1. Fetch document from database
        async with get_session() as session:
            repo = APIDocumentRepository(session)
            document = await repo.get_by_document_id(document_id)

        if document is None:
            raise ValueError(f"Document not found: {document_id}")

        # 2. Validate extraction is complete
        fields = document.fields
        if not fields:
            raise ValueError(
                f"Document {document_id} has no extracted data. "
                "Please ensure extraction is complete before screening."
            )

        # 3. Validate course exists (raises KeyError if not found)
        self._config.get_course(course_id)

        # 4. Run screening agent
        logger.info(
            f"Starting screening: document={document_id}, course={course_id}"
        )
        result = await self._agent.run_screening(
            document_id=document_id,
            course_id=course_id,
            cv_data=fields,
        )
        logger.info(
            f"Screening complete: document={document_id}, "
            f"eligibility={result.eligibility}, score={result.overall_score:.1%}"
        )

        return result

    def list_courses(self) -> List[CourseInfo]:
        """List all available courses."""
        return self._config.list_courses()

    def get_course(self, course_id: str) -> CourseInfo:
        """Get a single course by ID."""
        courses = self._config.list_courses()
        for course in courses:
            if course.course_id == course_id:
                return course
        raise KeyError(f"Course '{course_id}' not found")

    def get_course_details(self, course_id: str) -> Dict[str, Any]:
        """Get full course details including all criteria."""
        course_data = self._config.get_course(course_id)
        return {
            "course_id": course_id,
            "name": course_data.get("name", ""),
            "code": course_data.get("code", ""),
            "description": course_data.get("description", ""),
            "criteria": course_data.get("criteria", {}),
        }


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------
_engine_instance: Optional[ScreeningEngine] = None


def get_screening_engine() -> ScreeningEngine:
    """Get singleton ScreeningEngine instance."""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = ScreeningEngine()
    return _engine_instance
