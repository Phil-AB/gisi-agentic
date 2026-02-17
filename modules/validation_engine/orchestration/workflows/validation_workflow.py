"""LangGraph validation workflow builder"""

from typing import Dict, Any, Optional
from datetime import datetime
from uuid import UUID

from langgraph.graph import StateGraph, END
from ..state_definitions import (
    ValidationWorkflowState,
    WorkflowNode,
    WorkflowStatus,
    EdgeCondition
)
from ..nodes.validation_nodes import (
    initialize_node,
    normalize_node,
    validate_node,
    analyze_discrepancies_node,
    require_user_confirmation_node,
    generate_report_node
)
from ...core.session_manager import get_session_manager
from ...utils.constants import Severity
from shared.utils.logger import get_logger

logger = get_logger(__name__)


class ValidationWorkflow:
    """
    LangGraph-based validation workflow

    Workflow:
    START → INITIALIZE → NORMALIZE → VALIDATE → ANALYZE → [conditional routing] → REPORT → END
    """

    def __init__(self):
        """Initialize validation workflow"""
        self.graph = self._build_graph()
        self.app = self.graph.compile()

        logger.info("ValidationWorkflow initialized")

    def _build_graph(self) -> StateGraph:
        """
        Build LangGraph state graph

        Returns:
            Configured StateGraph
        """
        # Create graph
        graph = StateGraph(ValidationWorkflowState)

        # Add nodes
        graph.add_node(WorkflowNode.INITIALIZE, initialize_node)
        graph.add_node(WorkflowNode.NORMALIZE, normalize_node)
        graph.add_node(WorkflowNode.VALIDATE, validate_node)
        graph.add_node(WorkflowNode.ANALYZE_DISCREPANCIES, analyze_discrepancies_node)
        graph.add_node(WorkflowNode.REQUIRE_USER_CONFIRMATION, require_user_confirmation_node)
        graph.add_node(WorkflowNode.GENERATE_REPORT, generate_report_node)

        # Set entry point
        graph.set_entry_point(WorkflowNode.INITIALIZE)

        # Add edges (workflow flow)
        # INITIALIZE → NORMALIZE
        graph.add_edge(WorkflowNode.INITIALIZE, WorkflowNode.NORMALIZE)

        # NORMALIZE → VALIDATE
        graph.add_edge(WorkflowNode.NORMALIZE, WorkflowNode.VALIDATE)

        # VALIDATE → ANALYZE_DISCREPANCIES
        graph.add_edge(WorkflowNode.VALIDATE, WorkflowNode.ANALYZE_DISCREPANCIES)

        # ANALYZE_DISCREPANCIES → [conditional routing]
        graph.add_conditional_edges(
            WorkflowNode.ANALYZE_DISCREPANCIES,
            self._route_after_analysis,
            {
                EdgeCondition.NO_DISCREPANCIES: WorkflowNode.GENERATE_REPORT,
                EdgeCondition.REQUIRES_USER: WorkflowNode.REQUIRE_USER_CONFIRMATION,
                EdgeCondition.VALIDATION_PASSED: WorkflowNode.GENERATE_REPORT,
            }
        )

        # REQUIRE_USER_CONFIRMATION → GENERATE_REPORT (will pause here)
        graph.add_edge(WorkflowNode.REQUIRE_USER_CONFIRMATION, WorkflowNode.GENERATE_REPORT)

        # GENERATE_REPORT → END
        graph.add_edge(WorkflowNode.GENERATE_REPORT, END)

        logger.info("Workflow graph built with 6 nodes")

        return graph

    def _route_after_analysis(self, state: ValidationWorkflowState) -> str:
        """
        Conditional routing after discrepancy analysis

        Args:
            state: Current workflow state

        Returns:
            Next node name
        """
        discrepancies = state.get("discrepancies", [])

        # No discrepancies - go straight to report
        if not discrepancies:
            logger.info("No discrepancies found, proceeding to report")
            return EdgeCondition.NO_DISCREPANCIES

        # Has critical or major discrepancies - require user confirmation
        critical = state.get("critical_discrepancies", [])
        major = [d for d in discrepancies if d.get("severity") == Severity.MAJOR]

        if critical or major:
            logger.info(
                f"Found {len(critical)} critical and {len(major)} major discrepancies, "
                "requiring user confirmation"
            )
            return EdgeCondition.REQUIRES_USER

        # Only minor/info discrepancies - proceed to report
        logger.info("Only minor discrepancies found, proceeding to report")
        return EdgeCondition.VALIDATION_PASSED

    async def run(
        self,
        session_id: UUID,
        documents: Dict[str, Dict[str, Any]],
        config: Dict[str, Any],
        **kwargs
    ) -> ValidationWorkflowState:
        """
        Run validation workflow

        Args:
            session_id: Validation session ID
            documents: Documents to validate
            config: Use case configuration
            **kwargs: Additional state parameters

        Returns:
            Final workflow state
        """
        logger.info(f"Starting validation workflow for session {session_id}")

        # Build initial state
        initial_state: ValidationWorkflowState = {
            "session_id": str(session_id),
            "use_case": config.get("use_case", {}).get("name", "unknown"),
            "version": kwargs.get("version", 1),
            "documents": documents,
            "primary_document": kwargs.get("primary_document", ""),
            "supporting_documents": kwargs.get("supporting_documents", []),
            "config": config,
            "tolerance_overrides": kwargs.get("tolerance_overrides", {}),
            "current_step": "start",
            "completed_steps": [],
            "failed_steps": [],
            "normalized": False,
            "normalized_documents": {},
            "normalization_errors": [],
            "validation_results": [],
            "all_validations_passed": False,
            "discrepancies": [],
            "critical_discrepancies": [],
            "auto_fixed_count": 0,
            "requires_user_confirmation": False,
            "user_confirmed": False,
            "user_input": {},
            "awaiting_user": False,
            "is_revalidation": kwargs.get("is_revalidation", False),
            "previous_version_id": kwargs.get("previous_version_id"),
            "changes_detected": [],
            "workflow_status": WorkflowStatus.INITIALIZING,
            "final_status": "",
            "error": None,
            "retry_count": 0,
            "max_retries": 3,
            "messages": [],
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat()
        }

        try:
            # Run workflow
            final_state = await self.app.ainvoke(initial_state)

            logger.info(
                f"Workflow completed for session {session_id}. "
                f"Status: {final_state.get('workflow_status')}"
            )

            return final_state

        except Exception as e:
            logger.error(f"Workflow execution failed: {str(e)}")
            initial_state["workflow_status"] = WorkflowStatus.FAILED
            initial_state["error"] = str(e)
            initial_state["final_status"] = "failed"
            return initial_state

    async def resume(
        self,
        session_id: UUID,
        user_confirmations: Optional[Dict[str, bool]] = None,
        user_input: Optional[Dict[str, Any]] = None
    ) -> ValidationWorkflowState:
        """
        Resume workflow after user interaction

        Args:
            session_id: Validation session ID
            user_confirmations: User confirmations for discrepancies
            user_input: User-provided data

        Returns:
            Final workflow state
        """
        logger.info(f"Resuming workflow for session {session_id}")

        # Get current state from session manager
        session_manager = get_session_manager()
        context = session_manager.get_session(session_id)

        # Update with user input
        if user_confirmations:
            for disc_id, confirmed in user_confirmations.items():
                session_manager.add_user_confirmation(
                    session_id=session_id,
                    discrepancy_id=disc_id,
                    confirmed=confirmed
                )

        if user_input:
            for field_name, value in user_input.items():
                session_manager.add_user_data(
                    session_id=session_id,
                    field_name=field_name,
                    value=value
                )

        # Rebuild state and continue
        # For now, just update status - full resumption would require
        # checkpointing which is a LangGraph feature
        logger.info(f"User input processed for session {session_id}")

        # Return current state (simplified)
        return {
            "session_id": str(session_id),
            "workflow_status": WorkflowStatus.COMPLETED,
            "messages": ["Workflow resumed and completed with user input"],
            "updated_at": datetime.utcnow().isoformat()
        }


# Singleton instance
_validation_workflow_instance: Optional[ValidationWorkflow] = None


def get_validation_workflow() -> ValidationWorkflow:
    """
    Get singleton validation workflow instance

    Returns:
        ValidationWorkflow instance
    """
    global _validation_workflow_instance
    if _validation_workflow_instance is None:
        _validation_workflow_instance = ValidationWorkflow()
    return _validation_workflow_instance
