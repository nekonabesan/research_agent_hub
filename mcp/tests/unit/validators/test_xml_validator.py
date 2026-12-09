"""
make mcp-test-file tests/unit/validators/test_xml_validator.py
"""
import pytest

from research_agent_mcp.models.camoufox.request_models import (
    ValidationStatus,
)
from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.validators.xml_validator import XMLValidator


@pytest.fixture
def validator() -> XMLValidator:
    return XMLValidator()


def test_validate_valid_xml(
    validator: XMLValidator,
) -> None:
    response = RequestResponse(
        url="https://example.com/feed",
        status_code=200,
        headers={
            "Content-Type": "application/xml",
        },
        content=b"<feed />",
    )

    result = validator.validate(
        response=response,
    )

    assert result.status == ValidationStatus.VALID
    assert result.content_type == "application/xml"
    assert result.error_message is None


@pytest.mark.parametrize(
    ("content_type", "content"),
    [
        (
            "application/atom+xml",
            b'<feed xmlns="http://www.w3.org/2005/Atom"/>',
        ),
        (
            "application/rss+xml",
            b"<rss></rss>",
        ),
    ],
)
def test_validate_valid_xml_plus_suffix(
    validator: XMLValidator,
    content_type: str,
    content: bytes,
) -> None:
    response = RequestResponse(
        url="https://example.com/feed",
        status_code=200,
        headers={
            "Content-Type": content_type,
        },
        content=content,
    )

    result = validator.validate(
        response=response,
        )

    assert result.status == ValidationStatus.VALID
    assert result.content_type == content_type


def test_validate_invalid_xml_parse_error(
    validator: XMLValidator,
) -> None:
    response = RequestResponse(
        url="https://example.com/feed",
        status_code=200,
        headers={
            "Content-Type": "application/xml",
        },
        content=b"<feed>",
    )

    result = validator.validate(
        response=response,
    )

    assert result.status == ValidationStatus.INVALID
    assert result.content_type == "application/xml"
    assert (
        result.error_message
        == "no element found: line 1, column 6"
    )


def test_validate_invalid_xml_encoding_error(
    validator: XMLValidator,
) -> None:
    response = RequestResponse(
        url="https://example.com/feed",
        status_code=200,
        headers={
            "Content-Type": "application/xml",
        },
        content=(
            b'<?xml version="1.0" '
            b'encoding="not-a-real-encoding"?>'
            b"<feed/>"
        ),
    )

    result = validator.validate(
        response=response,
    )

    assert result.status == ValidationStatus.INVALID
    assert result.content_type == "application/xml"
    assert result.error_message == "unknown encoding: not-a-real-encoding"  


@pytest.mark.parametrize(
    "status_code",
    [
        301,
        400,
        404,
        429,
        500,
    ],
)
def test_validate_skipped_for_non_success_response(
    validator: XMLValidator,
    status_code: int,
) -> None:
    response = RequestResponse(
        url="https://example.com/feed",
        status_code=status_code,
        headers={
            "Content-Type": "application/xml",
        },
        content=b"<feed>",
    )

    result = validator.validate(
        response=response,
    )

    assert result.status == ValidationStatus.SKIPPED
    assert result.content_type == "application/xml"
    assert result.error_message is None


@pytest.mark.parametrize(
    "content_type",
    [
        "text/html",
        "application/json",
        "text/plain",
        "",
    ],
)
def test_validate_skipped_for_non_xml_content_type(
    validator: XMLValidator,
    content_type: str,
) -> None:
    headers: dict[str, str] = {}

    if content_type:
        headers["Content-Type"] = content_type

    response = RequestResponse(
        url="https://example.com/page",
        status_code=200,
        headers=headers,
        content=b"dummy",
    )

    result = validator.validate(
        response=response,
    )

    assert result.status == ValidationStatus.SKIPPED
    assert result.content_type == content_type.lower()
    assert result.error_message == "skipped_non_xml"


def test_validate_content_type_case_insensitive(
    validator: XMLValidator,
) -> None:
    response = RequestResponse(
        url="https://example.com/feed",
        status_code=200,
        headers={
            "CONTENT-TYPE": "TEXT/XML",
        },
        content=b"<feed />",
    )

    result = validator.validate(
        response=response,
    )

    assert result.status == ValidationStatus.VALID
    assert result.content_type == "text/xml"


def test_validate_removes_charset_from_content_type(
    validator: XMLValidator,
) -> None:
    response = RequestResponse(
        url="https://example.com/feed",
        status_code=200,
        headers={
            "Content-Type": (
                "application/atom+xml; charset=utf-8"
            ),
        },
        content=(
            b'<feed xmlns="http://www.w3.org/2005/Atom"/>'
        ),
    )

    result = validator.validate(
        response=response,
    )

    assert result.status == ValidationStatus.VALID
    assert result.content_type == "application/atom+xml"