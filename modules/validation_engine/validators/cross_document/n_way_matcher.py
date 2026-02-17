"""N-way matcher for multi-document field comparison"""

from typing import Dict, Any, List, Optional, Set
from ...core.base import IValidator, ValidationResult, ValidationContext
from ...validators.validator_registry import ValidatorRegistry
from ...utils.constants import ValidatorType, Severity, MatchType
from shared.utils.logger import get_logger

logger = get_logger(__name__)


@ValidatorRegistry.register("n_way_matcher")
class NWayMatcher(IValidator):
    """
    Validates that a field has the same value across N documents

    Critical for BOE validation where HS Code must match across
    BOE, Invoice, and Packing List.

    Config:
        field_name: Field name to match (e.g., "hs_code")
        documents: List of document types to check
            Example: ["bill_of_entry", "invoice", "packing_list"]
        match_type: Type of matching
            - "exact": Exact match (default)
            - "case_insensitive": Case-insensitive match
            - "normalized": Normalize whitespace and case
        require_all: Whether all documents must have the field (default: true)
        line_items: Whether to match line items (default: false)

    Example config:
        field_name: "hs_code"
        documents: ["bill_of_entry", "invoice", "packing_list"]
        match_type: "exact"
        require_all: true
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.validator_type = ValidatorType.CROSS_DOCUMENT
        self.validator_name = "n_way_matcher"

        self.field_name = config.get("field_name")
        self.documents = config.get("documents", [])
        self.match_type = config.get("match_type", MatchType.EXACT)
        self.require_all = config.get("require_all", True)
        self.line_items = config.get("line_items", False)

        logger.debug(
            f"NWayMatcher initialized for field '{self.field_name}' "
            f"across {len(self.documents)} documents"
        )

    async def validate(
        self,
        source_data: Dict[str, Any],
        target_data: Optional[Dict[str, Any]],
        context: ValidationContext
    ) -> List[ValidationResult]:
        """
        Validate N-way field matching

        Args:
            source_data: Source document data
            target_data: Target document data (optional)
            context: Validation context

        Returns:
            List of validation results
        """
        results = []

        # Gather field values from all specified documents
        field_values = {}
        missing_docs = []

        for doc_type in self.documents:
            doc_data = context.documents.get(doc_type)

            if not doc_data:
                missing_docs.append(doc_type)
                continue

            value = doc_data.get(self.field_name)

            if value is None:
                if self.require_all:
                    missing_docs.append(doc_type)
            else:
                field_values[doc_type] = value

        # Check for missing documents/fields
        if missing_docs:
            if self.require_all:
                results.append(ValidationResult(
                    validator_name=self.validator_name,
                    validator_type=self.validator_type,
                    field_name=self.field_name,
                    source_value=None,
                    target_value=None,
                    passed=False,
                    confidence=1.0,
                    severity=self.get_severity({}),
                    message=(
                        f"Field '{self.field_name}' missing from required documents: "
                        f"{', '.join(missing_docs)}"
                    )
                ))
                return results

        # Need at least 2 documents to compare
        if len(field_values) < 2:
            results.append(ValidationResult(
                validator_name=self.validator_name,
                validator_type=self.validator_type,
                field_name=self.field_name,
                source_value=None,
                target_value=None,
                passed=False,
                confidence=0.5,
                severity=Severity.MINOR,
                message=f"Field '{self.field_name}' found in less than 2 documents"
            ))
            return results

        # Check if all values match
        normalized_values = {
            doc: self._normalize_value(val, self.match_type)
            for doc, val in field_values.items()
        }

        unique_values = set(normalized_values.values())

        # All values should be identical
        if len(unique_values) == 1:
            # All match - SUCCESS
            results.append(ValidationResult(
                validator_name=self.validator_name,
                validator_type=self.validator_type,
                field_name=self.field_name,
                source_value=list(field_values.values())[0],
                target_value=None,
                passed=True,
                confidence=1.0,
                severity=Severity.INFO,
                message=(
                    f"Field '{self.field_name}' matches across all {len(field_values)} documents: "
                    f"{', '.join(field_values.keys())}"
                ),
                metadata={
                    "documents": list(field_values.keys()),
                    "value": list(unique_values)[0]
                }
            ))

        else:
            # Mismatches detected - find which documents differ
            mismatches = self._identify_mismatches(field_values, normalized_values)

            results.append(ValidationResult(
                validator_name=self.validator_name,
                validator_type=self.validator_type,
                field_name=self.field_name,
                source_value=field_values,
                target_value=None,
                passed=False,
                confidence=0.9,  # High confidence in detecting mismatch
                severity=self.get_severity({}),
                message=(
                    f"Field '{self.field_name}' mismatch across documents. "
                    f"Found {len(unique_values)} different values."
                ),
                discrepancy={
                    "field_name": self.field_name,
                    "documents": list(field_values.keys()),
                    "values": field_values,
                    "unique_values": list(unique_values),
                    "mismatches": mismatches
                }
            ))

            logger.warning(
                f"N-way mismatch for '{self.field_name}': {mismatches}"
            )

        return results

    def _normalize_value(self, value: Any, match_type: str) -> Any:
        """
        Normalize value based on match type

        Args:
            value: Value to normalize
            match_type: Type of matching

        Returns:
            Normalized value
        """
        if match_type == MatchType.EXACT:
            return value

        if isinstance(value, str):
            if match_type == MatchType.CASE_INSENSITIVE:
                return value.lower()

            elif match_type == "normalized":
                # Normalize whitespace and case
                return " ".join(value.lower().split())

        return value

    def _identify_mismatches(
        self,
        original_values: Dict[str, Any],
        normalized_values: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Identify which documents have mismatching values

        Args:
            original_values: Original field values by document
            normalized_values: Normalized values by document

        Returns:
            List of mismatch details
        """
        mismatches = []

        # Group documents by their normalized values
        value_groups: Dict[Any, List[str]] = {}
        for doc, norm_value in normalized_values.items():
            if norm_value not in value_groups:
                value_groups[norm_value] = []
            value_groups[norm_value].append(doc)

        # Create mismatch entries
        for norm_value, docs in value_groups.items():
            # Get original values for these docs
            orig_values = {doc: original_values[doc] for doc in docs}

            mismatches.append({
                "normalized_value": norm_value,
                "documents": docs,
                "original_values": orig_values
            })

        return mismatches

    def supports_field_type(self, field_type: str) -> bool:
        """Check if validator supports this field type"""
        return True  # Supports all field types
