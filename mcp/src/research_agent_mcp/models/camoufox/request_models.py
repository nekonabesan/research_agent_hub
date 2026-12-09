from enum import StrEnum
from dataclasses import dataclass

from playwright.async_api import Download, Response

@dataclass(slots=True, frozen=True)
class DownloadFlowResult:
    response: Response
    download: Download | None


class ValidationStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    SKIPPED = "skipped"

@dataclass(slots=True, frozen=True)
class XMLValidationResult:
    status: ValidationStatus
    content_type: str
    error_message: str | None = None
