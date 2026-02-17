"""
BOE Section-Specific Extractor

Extracts specific sections from Ghana BOE forms:
- Section 16: Currency rate
- Section 21: Mode of shipment
- Section 25: Description of goods
- Section 31: Tariff information
- Section 40: Duty calculations

Uses spatial coordinates and OCR to identify and extract section-specific data.
"""

from typing import Dict, Any, List, Optional
from decimal import Decimal
import re
from shared.contracts.boe_section_schemas import (
    BOESection16, BOESection21, BOESection25Item,
    BOESection31Item, BOESection40Item, BOEStructuredData
)
from shared.utils.logger import get_logger

logger = get_logger(__name__)


class BOESectionExtractor:
    """
    Extracts section-specific data from BOE forms

    Works with parsed document data from Reducto/Google Vision
    to identify and extract specific BOE sections.
    """

    def __init__(self):
        """Initialize BOE section extractor"""
        self.section_patterns = self._init_section_patterns()

    def _init_section_patterns(self) -> Dict[str, List[str]]:
        """Initialize regex patterns for section identification"""
        return {
            "section_16": [
                r"section\s*16",
                r"currency.*rate",
                r"exchange\s*rate",
                r"rate\s*of\s*exchange"
            ],
            "section_21": [
                r"section\s*21",
                r"entry.*exit",
                r"mode.*transport",
                r"(KIA|TMA|BORDER)",
            ],
            "section_25": [
                r"section\s*25",
                r"description.*goods",
                r"marks.*numbers",
            ],
            "section_31": [
                r"section\s*31",
                r"tariff.*code",
                r"hs.*code",
                r"statistical.*code",
            ],
            "section_40": [
                r"section\s*40",
                r"duty.*calculation",
                r"rate.*duty",
                r"amount.*payable",
            ]
        }

    def extract_sections(self, parsed_data: Dict[str, Any]) -> BOEStructuredData:
        """
        Extract all BOE sections from parsed document data

        Args:
            parsed_data: Parsed document data from OCR/parser

        Returns:
            BOEStructuredData with extracted sections
        """
        logger.info("Extracting BOE sections from parsed data")

        # Extract each section
        section_16 = self._extract_section_16(parsed_data)
        section_21 = self._extract_section_21(parsed_data)
        section_25 = self._extract_section_25(parsed_data)
        section_31 = self._extract_section_31(parsed_data)
        section_40 = self._extract_section_40(parsed_data)

        # Build structured data
        boe_data = BOEStructuredData(
            declaration_number=self._extract_field(parsed_data, ["declaration_number", "declaration_no", "boe_number"]),
            section_16=section_16,
            section_21=section_21,
            section_25=section_25,
            section_31=section_31,
            section_40=section_40
        )

        logger.info(f"BOE sections extracted: 16={section_16 is not None}, 21={section_21 is not None}, "
                   f"25={len(section_25)} items, 31={len(section_31)} items, 40={len(section_40)} items")

        return boe_data

    def _extract_section_16(self, parsed_data: Dict[str, Any]) -> Optional[BOESection16]:
        """Extract Section 16: Currency Exchange Rate"""
        try:
            currency_code = self._extract_field(parsed_data, [
                "currency", "currency_code", "section_16.currency"
            ])

            exchange_rate = self._extract_field(parsed_data, [
                "exchange_rate", "rate", "section_16.rate"
            ])

            if currency_code or exchange_rate:
                return BOESection16(
                    currency_code=currency_code,
                    exchange_rate=self._to_decimal(exchange_rate) if exchange_rate else None
                )
        except Exception as e:
            logger.warning(f"Error extracting Section 16: {e}")

        return None

    def _extract_section_21(self, parsed_data: Dict[str, Any]) -> Optional[BOESection21]:
        """Extract Section 21: Mode of Shipment"""
        try:
            entry_exit_code = self._extract_field(parsed_data, [
                "entry_exit", "entry_exit_code", "section_21",
                "mode_of_transport", "port_code"
            ])

            port_name = self._extract_field(parsed_data, [
                "port_of_entry", "port_name", "entry_point"
            ])

            if entry_exit_code or port_name:
                section_21 = BOESection21(
                    entry_exit_code=entry_exit_code,
                    port_of_entry=port_name
                )
                # Determine transport mode
                section_21.mode_of_transport = section_21.get_transport_mode()
                return section_21

        except Exception as e:
            logger.warning(f"Error extracting Section 21: {e}")

        return None

    def _extract_section_25(self, parsed_data: Dict[str, Any]) -> List[BOESection25Item]:
        """Extract Section 25: Description of Goods"""
        items = []

        try:
            # Try to extract line items
            line_items = parsed_data.get("line_items", [])
            descriptions = parsed_data.get("descriptions", [])

            # If we have line items with descriptions
            if line_items:
                for i, item in enumerate(line_items, 1):
                    description = item.get("description") or item.get("product_description")
                    if description:
                        items.append(BOESection25Item(
                            line_number=i,
                            description=description,
                            marks_and_numbers=item.get("marks_and_numbers")
                        ))

            # Fallback: single description
            elif descriptions:
                for i, desc in enumerate(descriptions, 1):
                    items.append(BOESection25Item(
                        line_number=i,
                        description=desc
                    ))

            # Another fallback: check for 'description' field
            elif parsed_data.get("description"):
                items.append(BOESection25Item(
                    line_number=1,
                    description=parsed_data.get("description")
                ))

        except Exception as e:
            logger.warning(f"Error extracting Section 25: {e}")

        return items

    def _extract_section_31(self, parsed_data: Dict[str, Any]) -> List[BOESection31Item]:
        """Extract Section 31: Tariff Information"""
        items = []

        try:
            line_items = parsed_data.get("line_items", [])

            if line_items:
                for i, item in enumerate(line_items, 1):
                    items.append(BOESection31Item(
                        line_number=i,
                        hs_code=item.get("hs_code"),
                        country_of_origin=item.get("country_of_origin"),
                        quantity=self._to_decimal(item.get("quantity")),
                        unit_of_measure=item.get("unit_of_measure"),
                        net_weight=self._to_decimal(item.get("net_weight")),
                        unit_value=self._to_decimal(item.get("unit_value") or item.get("unit_price")),
                        total_value=self._to_decimal(item.get("total_value"))
                    ))

            # Fallback: single item from top-level fields
            elif parsed_data.get("hs_code"):
                items.append(BOESection31Item(
                    line_number=1,
                    hs_code=parsed_data.get("hs_code"),
                    country_of_origin=parsed_data.get("country_of_origin"),
                    quantity=self._to_decimal(parsed_data.get("quantity")),
                    net_weight=self._to_decimal(parsed_data.get("net_weight")),
                    total_value=self._to_decimal(parsed_data.get("total_value"))
                ))

        except Exception as e:
            logger.warning(f"Error extracting Section 31: {e}")

        return items

    def _extract_section_40(self, parsed_data: Dict[str, Any]) -> List[BOESection40Item]:
        """Extract Section 40: Duty and Tax Calculations"""
        items = []

        try:
            line_items = parsed_data.get("line_items", [])

            if line_items:
                for i, item in enumerate(line_items, 1):
                    items.append(BOESection40Item(
                        line_number=i,
                        duty_rate_percent=self._to_decimal(item.get("duty_rate")),
                        duty_amount=self._to_decimal(item.get("duty_amount")),
                        vat_rate_percent=self._to_decimal(item.get("vat_rate")),
                        vat_amount=self._to_decimal(item.get("vat_amount")),
                        nhil_amount=self._to_decimal(item.get("nhil_amount")),
                        getfund_amount=self._to_decimal(item.get("getfund_amount")),
                        total_amount=self._to_decimal(item.get("total_amount"))
                    ))

            # Fallback: single item from top-level
            elif parsed_data.get("duty_amount") or parsed_data.get("duty_rate"):
                items.append(BOESection40Item(
                    line_number=1,
                    duty_rate_percent=self._to_decimal(parsed_data.get("duty_rate")),
                    duty_amount=self._to_decimal(parsed_data.get("duty_amount")),
                    vat_rate_percent=self._to_decimal(parsed_data.get("vat_rate")),
                    vat_amount=self._to_decimal(parsed_data.get("vat_amount")),
                    total_amount=self._to_decimal(parsed_data.get("total_amount"))
                ))

        except Exception as e:
            logger.warning(f"Error extracting Section 40: {e}")

        return items

    def _extract_field(self, data: Dict[str, Any], field_names: List[str]) -> Optional[Any]:
        """Try to extract field from multiple possible field names"""
        for field_name in field_names:
            # Handle nested fields with dot notation
            if "." in field_name:
                value = self._get_nested_value(data, field_name)
            else:
                value = data.get(field_name)

            if value is not None:
                return value

        return None

    def _get_nested_value(self, data: Dict[str, Any], path: str) -> Optional[Any]:
        """Get nested value using dot notation"""
        try:
            value = data
            for key in path.split("."):
                if isinstance(value, dict):
                    value = value.get(key)
                else:
                    return None
            return value
        except:
            return None

    def _to_decimal(self, value: Any) -> Optional[Decimal]:
        """Convert value to Decimal"""
        if value is None:
            return None
        if isinstance(value, Decimal):
            return value
        try:
            return Decimal(str(value))
        except:
            return None


def extract_boe_sections(parsed_data: Dict[str, Any]) -> BOEStructuredData:
    """
    Convenience function to extract BOE sections

    Args:
        parsed_data: Parsed document data

    Returns:
        BOEStructuredData with extracted sections
    """
    extractor = BOESectionExtractor()
    return extractor.extract_sections(parsed_data)
