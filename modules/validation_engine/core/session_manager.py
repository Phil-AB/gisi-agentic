"""Session manager for validation engine"""

from typing import Dict, Any, List, Optional
from uuid import UUID, uuid4
from datetime import datetime

from .base import ValidationContext, ValidationResult, Discrepancy, ValidationResultSummary
from .config_loader import get_config_loader
from ..utils.constants import (
    ValidationStatus, SessionType, FinalStatus, Severity
)
from ..utils.exceptions import SessionNotFoundException
from shared.utils.logger import get_logger

logger = get_logger(__name__)


class SessionManager:
    """
    Manage validation session lifecycle

    Handles:
    - Session creation and tracking
    - Version management
    - State persistence
    - Results aggregation
    """

    def __init__(self):
        """Initialize session manager"""
        self.config_loader = get_config_loader()
        self._sessions: Dict[UUID, ValidationContext] = {}
        logger.info("SessionManager initialized")

    async def create_session(
        self,
        use_case: str,
        documents: Dict[str, Dict[str, Any]],
        primary_document: str,
        supporting_documents: List[str],
        tolerance_overrides: Optional[Dict[str, float]] = None,
        is_revalidation: bool = False,
        previous_version_id: Optional[UUID] = None,
        user_provided_data: Optional[Dict[str, Any]] = None
    ) -> ValidationContext:
        """
        Create a new validation session

        Args:
            use_case: Use case name (e.g., "boe_validation")
            documents: Extracted document data {doc_type: data}
            primary_document: Primary document type
            supporting_documents: List of supporting document types
            tolerance_overrides: Per-session tolerance overrides
            is_revalidation: Whether this is a revalidation
            previous_version_id: Previous version ID (for revalidation)
            user_provided_data: User-provided data for missing fields

        Returns:
            ValidationContext for the session

        Raises:
            UseCaseNotFoundException: If use case not found
            ValidationConfigException: If config is invalid
        """
        # Load use case config
        config = self.config_loader.load_use_case(use_case)

        # Generate session ID
        session_id = uuid4()

        # Determine version number
        version = 1
        if is_revalidation and previous_version_id:
            previous_context = self.get_session(previous_version_id)
            version = previous_context.version + 1

        # Create context
        context = ValidationContext(
            session_id=session_id,
            use_case=use_case,
            version=version,
            documents=documents,
            primary_document=primary_document,
            supporting_documents=supporting_documents,
            config=config,
            tolerance_overrides=tolerance_overrides or {},
            current_step="initialize",
            is_revalidation=is_revalidation,
            previous_version_id=previous_version_id,
            user_provided_data=user_provided_data or {},
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )

        # Store session
        self._sessions[session_id] = context

        logger.info(
            f"Created validation session {session_id} for use case '{use_case}' "
            f"(version {version}, revalidation: {is_revalidation})"
        )

        return context

    def get_session(self, session_id: UUID) -> ValidationContext:
        """
        Get validation session by ID

        Args:
            session_id: Session UUID

        Returns:
            ValidationContext

        Raises:
            SessionNotFoundException: If session not found
        """
        if session_id not in self._sessions:
            raise SessionNotFoundException(
                f"Session {session_id} not found"
            )

        return self._sessions[session_id]

    def update_session(self, context: ValidationContext):
        """
        Update validation session

        Args:
            context: Updated validation context
        """
        context.updated_at = datetime.utcnow()
        self._sessions[context.session_id] = context

        logger.debug(f"Updated session {context.session_id}")

    def update_step(self, session_id: UUID, step: str):
        """
        Update current workflow step

        Args:
            session_id: Session UUID
            step: New workflow step
        """
        context = self.get_session(session_id)
        context.current_step = step
        self.update_session(context)

        logger.info(f"Session {session_id} moved to step: {step}")

    def add_validation_results(
        self,
        session_id: UUID,
        results: List[ValidationResult]
    ):
        """
        Add validation results to session

        Args:
            session_id: Session UUID
            results: List of validation results
        """
        context = self.get_session(session_id)
        context.validation_results.extend(results)
        self.update_session(context)

        logger.debug(
            f"Added {len(results)} validation results to session {session_id}"
        )

    def add_discrepancies(
        self,
        session_id: UUID,
        discrepancies: List[Discrepancy]
    ):
        """
        Add discrepancies to session

        Args:
            session_id: Session UUID
            discrepancies: List of discrepancies
        """
        context = self.get_session(session_id)
        context.discrepancies.extend(discrepancies)
        self.update_session(context)

        logger.info(
            f"Added {len(discrepancies)} discrepancies to session {session_id}"
        )

    def add_user_confirmation(
        self,
        session_id: UUID,
        discrepancy_id: str,
        confirmed: bool,
        comment: Optional[str] = None
    ):
        """
        Add user confirmation for discrepancy

        Args:
            session_id: Session UUID
            discrepancy_id: Discrepancy UUID
            confirmed: Whether user confirmed discrepancy
            comment: Optional user comment
        """
        context = self.get_session(session_id)

        # Find and update discrepancy
        for discrepancy in context.discrepancies:
            if str(discrepancy.id) == discrepancy_id:
                discrepancy.user_confirmed = confirmed
                discrepancy.user_comment = comment
                break

        # Store confirmation in context
        context.user_confirmations[discrepancy_id] = confirmed

        self.update_session(context)

        logger.info(
            f"User {'confirmed' if confirmed else 'rejected'} "
            f"discrepancy {discrepancy_id} in session {session_id}"
        )

    def add_user_data(
        self,
        session_id: UUID,
        field_name: str,
        value: Any
    ):
        """
        Add user-provided data for missing field

        Args:
            session_id: Session UUID
            field_name: Field name
            value: Field value
        """
        context = self.get_session(session_id)
        context.user_provided_data[field_name] = value
        self.update_session(context)

        logger.info(
            f"Added user data for field '{field_name}' in session {session_id}"
        )

    def get_summary(self, session_id: UUID) -> ValidationResultSummary:
        """
        Get validation results summary

        Args:
            session_id: Session UUID

        Returns:
            ValidationResultSummary
        """
        context = self.get_session(session_id)

        # Count validations
        total_validations = len(context.validation_results)
        passed_validations = sum(
            1 for r in context.validation_results if r.passed
        )
        failed_validations = total_validations - passed_validations

        # Count discrepancies by severity
        total_discrepancies = len(context.discrepancies)
        critical = sum(
            1 for d in context.discrepancies
            if d.severity == Severity.CRITICAL
        )
        major = sum(
            1 for d in context.discrepancies
            if d.severity == Severity.MAJOR
        )
        minor = sum(
            1 for d in context.discrepancies
            if d.severity == Severity.MINOR
        )
        info = sum(
            1 for d in context.discrepancies
            if d.severity == Severity.INFO
        )

        # Count auto-fixes
        auto_fixed = sum(
            1 for d in context.discrepancies if d.auto_fixed
        )

        # Calculate average confidence
        avg_confidence = 0.0
        if context.validation_results:
            avg_confidence = sum(
                r.confidence for r in context.validation_results
            ) / len(context.validation_results)

        # Determine status
        all_passed = failed_validations == 0
        has_critical = critical > 0
        requires_confirmation = any(
            d.severity in [Severity.CRITICAL, Severity.MAJOR]
            and d.user_confirmed is None
            for d in context.discrepancies
        )

        return ValidationResultSummary(
            total_validations=total_validations,
            passed_validations=passed_validations,
            failed_validations=failed_validations,
            total_discrepancies=total_discrepancies,
            critical_discrepancies=critical,
            major_discrepancies=major,
            minor_discrepancies=minor,
            info_discrepancies=info,
            auto_fixed_count=auto_fixed,
            all_validations_passed=all_passed,
            has_critical_discrepancies=has_critical,
            requires_user_confirmation=requires_confirmation,
            average_confidence=avg_confidence
        )

    def list_sessions(
        self,
        use_case: Optional[str] = None,
        is_revalidation: Optional[bool] = None
    ) -> List[UUID]:
        """
        List session IDs with optional filtering

        Args:
            use_case: Filter by use case name
            is_revalidation: Filter by revalidation flag

        Returns:
            List of session UUIDs
        """
        sessions = []

        for session_id, context in self._sessions.items():
            # Apply filters
            if use_case and context.use_case != use_case:
                continue
            if is_revalidation is not None and context.is_revalidation != is_revalidation:
                continue

            sessions.append(session_id)

        return sessions

    def get_version_chain(self, session_id: UUID) -> List[UUID]:
        """
        Get version chain for a session (V1 -> V2 -> V3...)

        Args:
            session_id: Session UUID

        Returns:
            List of session UUIDs in version order
        """
        context = self.get_session(session_id)

        # Build chain backwards
        chain = [session_id]
        current_id = context.previous_version_id

        while current_id:
            chain.insert(0, current_id)
            try:
                prev_context = self.get_session(current_id)
                current_id = prev_context.previous_version_id
            except SessionNotFoundException:
                break

        return chain

    def delete_session(self, session_id: UUID):
        """
        Delete validation session

        Args:
            session_id: Session UUID

        Raises:
            SessionNotFoundException: If session not found
        """
        if session_id not in self._sessions:
            raise SessionNotFoundException(
                f"Session {session_id} not found"
            )

        del self._sessions[session_id]
        logger.info(f"Deleted session {session_id}")

    def clear_all_sessions(self):
        """Clear all sessions (useful for testing)"""
        self._sessions.clear()
        logger.info("Cleared all sessions")


# Singleton instance
_session_manager_instance: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """
    Get singleton session manager instance

    Returns:
        SessionManager instance
    """
    global _session_manager_instance
    if _session_manager_instance is None:
        _session_manager_instance = SessionManager()
    return _session_manager_instance
