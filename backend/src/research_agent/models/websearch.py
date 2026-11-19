# backend/src/research_agent/models/websearch.py

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class WebSearchArguments(BaseModel):
    """Web検索ツールの入力パラメータ。"""

    model_config = ConfigDict(extra="forbid")

    query: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=256,
        ),
    ]

    max_results: Annotated[int, Field(ge=1, le=20)] = 5

    region: str = "us-en"