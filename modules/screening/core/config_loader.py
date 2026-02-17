"""
Screening config loader.

Loads course criteria from YAML configuration files.
Provides cached access to course definitions and criteria.
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from modules.screening.core.models import CourseInfo

logger = logging.getLogger(__name__)

# Default config directory relative to project root
_DEFAULT_CONFIG_DIR = Path(__file__).resolve().parents[3] / "config" / "screening"


class ScreeningConfigLoader:
    """Loads and caches screening course criteria from YAML config."""

    def __init__(self, config_path: Optional[Path] = None):
        self._config_path = config_path or _DEFAULT_CONFIG_DIR
        self._courses_cache: Optional[Dict[str, Any]] = None
        self._screening_settings_cache: Optional[Dict[str, Any]] = None

    def _load_yaml(self) -> Dict[str, Any]:
        """Load the courses YAML file."""
        courses_file = self._config_path / "courses.yaml"
        if not courses_file.exists():
            raise FileNotFoundError(
                f"Screening config not found: {courses_file}"
            )

        with open(courses_file, "r") as f:
            return yaml.safe_load(f)

    def _ensure_loaded(self) -> None:
        """Ensure config is loaded and cached."""
        if self._courses_cache is None:
            data = self._load_yaml()
            self._courses_cache = data.get("courses", {})
            self._screening_settings = data.get("screening", {})

    def load_courses(self) -> Dict[str, Any]:
        """Load all courses from YAML config."""
        self._ensure_loaded()
        return self._courses_cache

    def get_course(self, course_id: str) -> Dict[str, Any]:
        """Get a single course config by ID.

        Raises:
            KeyError: If course_id not found.
        """
        self._ensure_loaded()
        course = self._courses_cache.get(course_id)
        if course is None:
            available = list(self._courses_cache.keys())
            raise KeyError(
                f"Course '{course_id}' not found. Available: {available}"
            )
        return course

    def get_course_criteria(self, course_id: str) -> Dict[str, Any]:
        """Get only the criteria section for a course."""
        course = self.get_course(course_id)
        return course.get("criteria", {})

    def get_screening_settings(self) -> Dict[str, Any]:
        """Get global screening settings (thresholds, weights)."""
        self._ensure_loaded()
        return self._screening_settings

    def list_courses(self) -> List[CourseInfo]:
        """List all available courses as CourseInfo objects."""
        self._ensure_loaded()
        result = []
        for course_id, course_data in self._courses_cache.items():
            criteria = course_data.get("criteria", {})
            criteria_summary = {}
            for category, details in criteria.items():
                criteria_summary[category] = {
                    "required": details.get("required", False),
                }
                if category == "education":
                    criteria_summary[category]["minimum_level"] = details.get(
                        "minimum_level"
                    )
                elif category == "experience":
                    criteria_summary[category]["minimum_years"] = details.get(
                        "minimum_years"
                    )

            result.append(
                CourseInfo(
                    course_id=course_id,
                    name=course_data.get("name", ""),
                    code=course_data.get("code", ""),
                    description=course_data.get("description", ""),
                    criteria_summary=criteria_summary,
                )
            )
        return result

    def reload(self) -> None:
        """Clear cache and force reload on next access."""
        self._courses_cache = None
        self._screening_settings_cache = None
        logger.info("Screening config cache cleared")


# ---------------------------------------------------------------------------
# Singleton access
# ---------------------------------------------------------------------------
_config_loader_instance: Optional[ScreeningConfigLoader] = None


def get_screening_config() -> ScreeningConfigLoader:
    """Get singleton ScreeningConfigLoader instance."""
    global _config_loader_instance
    if _config_loader_instance is None:
        _config_loader_instance = ScreeningConfigLoader()
    return _config_loader_instance
