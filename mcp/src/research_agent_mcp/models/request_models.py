from dataclasses import dataclass


@dataclass(slots=True)
class RequestResponse:
    url: str
    status_code: int
    headers: dict[str, str]
    content: bytes