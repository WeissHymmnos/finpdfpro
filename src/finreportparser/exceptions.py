"""Domain exceptions for FinReportParser.

Prefer these over bare ``Exception`` at public boundaries so callers can
distinguish configuration, document, and backend failures.
"""

from __future__ import annotations


class FinReportParserError(Exception):
    """Base error for the package."""


class ConfigError(FinReportParserError):
    """Invalid or missing configuration."""


class DocumentError(FinReportParserError):
    """PDF document cannot be processed (encrypted, corrupt, empty)."""


class BackendUnavailable(FinReportParserError):
    """Optional OCR/VLM/structure backend is not installed or failed to load."""


class ExtractionFailed(FinReportParserError):
    """Backend loaded but extraction failed for a page/region."""
