import xml.etree.ElementTree as ET

from research_agent_mcp.models.camoufox.request_models import (
    ValidationStatus, 
    XMLValidationResult
)
from research_agent_mcp.models.request_models import RequestResponse


class XMLValidator:

    def __init__(self) -> None:
        pass

    @staticmethod
    def _get_content_type(
        response: RequestResponse,
    ) -> str:
        return next(
            (
                value.split(";", 1)[0]
                .strip()
                .lower()
                for name, value in response.headers.items()
                if name.lower() == "content-type"
            ),
            "",
        )
    
    def validate(
        self,
        response: RequestResponse,
    ) -> XMLValidationResult:
        try:
            # XMLコンテンツタイプを持つ成功レスポンスのみを検証する
            content_type = self._get_content_type(response)
            # 成功レスポンス以外は検証しない
            if not (200 <= response.status_code < 300):
                return XMLValidationResult(
                    status=ValidationStatus.SKIPPED,
                    content_type=content_type,
                )
            # XMLコンテンツタイプ以外は検証しない
            if not (
                content_type in (
                    "application/xml",
                    "text/xml",
                )
                or content_type.endswith("+xml")
            ):
                return XMLValidationResult(
                    status=ValidationStatus.SKIPPED,
                    content_type=content_type,
                    error_message="skipped_non_xml",
                )
            # XMLとして解析できないレスポンスはエラーとする
            ET.fromstring(response.content)
            # XMLとして解析できたレスポンスは有効とする
            return XMLValidationResult(
                status=ValidationStatus.VALID,
                content_type=content_type,
                error_message=None,
            )
        except ET.ParseError as e:
            return XMLValidationResult(
                status=ValidationStatus.INVALID,
                content_type=content_type,
                error_message=str(e),
            )
        except LookupError as e:
            return XMLValidationResult(
                status=ValidationStatus.INVALID,
                content_type=content_type,
                error_message=str(e),
            )
        except ValueError as e:
            return XMLValidationResult(
                status=ValidationStatus.INVALID,
                content_type=content_type,
                error_message=str(e),
            )