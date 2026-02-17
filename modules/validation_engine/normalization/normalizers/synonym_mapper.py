"""Synonym mapper for field name resolution"""

from typing import Dict, Any, Optional, List, Set
from difflib import SequenceMatcher
from ...core.config_loader import get_config_loader
from ...utils.exceptions import NormalizationException
from shared.utils.logger import get_logger
from shared.providers.llm_provider import get_llm_provider

logger = get_logger(__name__)


class SynonymMapper:
    """
    Maps field name variations to canonical names

    Handles:
    - French ↔ English translations (Poids Net → net_weight)
    - Case variations (NetWeight → net_weight)
    - Formatting differences (net_weight → NetWeight)

    Strategy:
    1. Try exact match (fast)
    2. Try case-insensitive match
    3. Try config synonym lookup
    4. Try fuzzy matching (similarity > 0.85)
    5. Try LLM semantic matching (if enabled)
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize synonym mapper

        Args:
            config: Normalization configuration
        """
        self.config = config or {}

        # Load normalization config
        config_loader = get_config_loader()
        norm_config = config_loader.load_normalization_config()

        # Synonym mapping settings
        self.synonym_config = norm_config.get("synonym_mapping", {})
        self.enabled = self.synonym_config.get("enabled", True)

        # LLM fallback settings
        llm_fallback_config = self.synonym_config.get("llm_fallback", {})
        self.llm_enabled = llm_fallback_config.get("enabled", False)
        self.llm_provider = llm_fallback_config.get("provider", "google")
        self.llm_model = llm_fallback_config.get("model", "default")
        self.llm_confidence_threshold = llm_fallback_config.get("confidence_threshold", 0.8)
        self.cache_llm_results = llm_fallback_config.get("cache_successful_mappings", True)

        # Build synonym dictionary
        self.synonyms = norm_config.get("synonym_mapping", {}).get("synonyms", {})

        # Build reverse lookup (synonym -> canonical)
        self.reverse_lookup: Dict[str, str] = {}
        self._build_reverse_lookup()

        # Cache for performance
        self.cache: Dict[str, str] = {}

        logger.info(
            f"SynonymMapper initialized with {len(self.synonyms)} canonical fields, "
            f"{len(self.reverse_lookup)} total synonyms"
        )

    def _build_reverse_lookup(self):
        """Build reverse lookup dictionary: synonym -> canonical name"""
        for canonical, synonym_list in self.synonyms.items():
            # Add canonical name itself
            self.reverse_lookup[canonical] = canonical
            self.reverse_lookup[canonical.lower()] = canonical

            # Add all synonyms
            for synonym in synonym_list:
                self.reverse_lookup[synonym] = canonical
                self.reverse_lookup[synonym.lower()] = canonical

    def map_field_name(
        self,
        field_name: str,
        context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Map field name to canonical name

        Args:
            field_name: Field name to map
            context: Optional context (document type, etc.)

        Returns:
            Canonical field name (or original if no mapping found)
        """
        if not self.enabled:
            return field_name

        # Check cache first
        if field_name in self.cache:
            return self.cache[field_name]

        # Step 1: Exact match in reverse lookup
        if field_name in self.reverse_lookup:
            canonical = self.reverse_lookup[field_name]
            self.cache[field_name] = canonical
            return canonical

        # Step 2: Case-insensitive match
        field_lower = field_name.lower()
        if field_lower in self.reverse_lookup:
            canonical = self.reverse_lookup[field_lower]
            self.cache[field_name] = canonical
            return canonical

        # Step 3: Fuzzy matching (similarity > 0.85)
        fuzzy_match = self._fuzzy_match(field_name)
        if fuzzy_match:
            self.cache[field_name] = fuzzy_match
            return fuzzy_match

        # Step 4: LLM semantic matching (if enabled)
        if self.llm_enabled:
            llm_match = self._llm_match(field_name, context)
            if llm_match:
                self.cache[field_name] = llm_match
                return llm_match

        # No mapping found - return original
        logger.debug(f"No synonym mapping found for field: {field_name}")
        return field_name

    def map_document_fields(
        self,
        document: Dict[str, Any],
        document_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Map all field names in a document to canonical names

        Args:
            document: Document with original field names
            document_type: Optional document type for context

        Returns:
            Document with canonical field names
        """
        if not self.enabled:
            return document

        normalized = {}
        context = {"document_type": document_type} if document_type else None

        for field_name, value in document.items():
            canonical_name = self.map_field_name(field_name, context)
            normalized[canonical_name] = value

        return normalized

    def _fuzzy_match(self, field_name: str, threshold: float = 0.85) -> Optional[str]:
        """
        Find fuzzy match using string similarity

        Args:
            field_name: Field name to match
            threshold: Similarity threshold (0.0-1.0)

        Returns:
            Canonical name if match found, None otherwise
        """
        best_match = None
        best_score = 0.0

        # Compare with all known synonyms
        field_lower = field_name.lower()

        for synonym, canonical in self.reverse_lookup.items():
            # Calculate similarity
            similarity = SequenceMatcher(None, field_lower, synonym.lower()).ratio()

            if similarity > best_score and similarity >= threshold:
                best_score = similarity
                best_match = canonical

        if best_match:
            logger.debug(
                f"Fuzzy match found: '{field_name}' → '{best_match}' "
                f"(similarity: {best_score:.2%})"
            )

        return best_match

    def _llm_match(
        self,
        field_name: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """
        Use LLM to find semantic match

        Args:
            field_name: Field name to match
            context: Optional context

        Returns:
            Canonical name if match found, None otherwise
        """
        try:
            # Get available canonical fields
            canonical_fields = list(self.synonyms.keys())

            # Build prompt
            prompt = self._build_llm_prompt(field_name, canonical_fields, context)

            # Get LLM provider
            llm = get_llm_provider(self.llm_provider, self.llm_model)

            # Query LLM
            response = llm.generate(prompt)

            # Parse response
            canonical, confidence = self._parse_llm_response(response, canonical_fields)

            if canonical and confidence >= self.llm_confidence_threshold:
                logger.info(
                    f"LLM match found: '{field_name}' → '{canonical}' "
                    f"(confidence: {confidence:.2%})"
                )

                # Cache successful mapping
                if self.cache_llm_results:
                    # TODO: Add to config file for future use
                    pass

                return canonical

            return None

        except Exception as e:
            logger.error(f"LLM matching failed for '{field_name}': {str(e)}")
            return None

    def _build_llm_prompt(
        self,
        field_name: str,
        canonical_fields: List[str],
        context: Optional[Dict[str, Any]]
    ) -> str:
        """Build prompt for LLM semantic matching"""
        context_str = ""
        if context and context.get("document_type"):
            context_str = f"\nDocument type: {context['document_type']}"

        return f"""Given the field name "{field_name}", which of these canonical fields is the best match?{context_str}

Canonical fields:
{', '.join(canonical_fields)}

If the field name is semantically equivalent to one of the canonical fields, respond with:
MATCH: <canonical_field_name>
CONFIDENCE: <0.0-1.0>

If no good match exists, respond with:
NO_MATCH

Consider:
- Semantic meaning (e.g., "Poids Net" = "net_weight")
- Language translations (French ↔ English)
- Abbreviations (e.g., "Net Wt" = "net_weight")
- Common variations"""

    def _parse_llm_response(
        self,
        response: str,
        canonical_fields: List[str]
    ) -> tuple[Optional[str], float]:
        """
        Parse LLM response to extract match and confidence

        Returns:
            Tuple of (canonical_name, confidence)
        """
        lines = response.strip().split("\n")

        canonical = None
        confidence = 0.0

        for line in lines:
            line = line.strip()

            if line.startswith("NO_MATCH"):
                return None, 0.0

            if line.startswith("MATCH:"):
                canonical = line.replace("MATCH:", "").strip()

                # Validate it's a real canonical field
                if canonical not in canonical_fields:
                    logger.warning(f"LLM returned invalid canonical field: {canonical}")
                    return None, 0.0

            if line.startswith("CONFIDENCE:"):
                try:
                    confidence = float(line.replace("CONFIDENCE:", "").strip())
                except ValueError:
                    confidence = 0.0

        return canonical, confidence

    def get_mapping_stats(self) -> Dict[str, Any]:
        """
        Get synonym mapping statistics

        Returns:
            Dictionary with mapping statistics
        """
        return {
            "canonical_fields": len(self.synonyms),
            "total_synonyms": len(self.reverse_lookup),
            "cached_mappings": len(self.cache),
            "llm_enabled": self.llm_enabled,
            "enabled": self.enabled
        }

    def clear_cache(self):
        """Clear mapping cache"""
        self.cache.clear()
        logger.info("Synonym mapping cache cleared")

    def add_synonym(self, canonical: str, synonym: str):
        """
        Add a new synonym mapping

        Args:
            canonical: Canonical field name
            synonym: Synonym to add
        """
        if canonical not in self.synonyms:
            self.synonyms[canonical] = []

        if synonym not in self.synonyms[canonical]:
            self.synonyms[canonical].append(synonym)
            self.reverse_lookup[synonym] = canonical
            self.reverse_lookup[synonym.lower()] = canonical

            logger.info(f"Added synonym: '{synonym}' → '{canonical}'")
