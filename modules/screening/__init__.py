"""
Screening Module — CV screening against course eligibility criteria.

Provides a LangGraph-based screening agent that evaluates extracted
CV data against configurable course criteria.

Usage:
    from modules.screening.core.engine import get_screening_engine
    engine = get_screening_engine()
    result = await engine.evaluate(document_id, course_id)
"""

__version__ = "1.0.0"

from modules.screening.core.models import (
    CourseInfo,
    CriterionResult,
    ScreeningResult,
)
from modules.screening.core.config_loader import (
    ScreeningConfigLoader,
    get_screening_config,
)

__all__ = [
    "ScreeningConfigLoader",
    "get_screening_config",
    "ScreeningResult",
    "CriterionResult",
    "CourseInfo",
]
