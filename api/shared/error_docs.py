"""How errors are described in the OpenAPI spec."""

from pydantic import BaseModel, Field


class Error(BaseModel):
    code: str = Field(description="Stable code for the kind of error.", examples=["parcel_not_found"])
    message: str = Field(description="What went wrong, in plain words.", examples=["Parcel LP-9999 was not found."])


def error_docs(extra: dict[int, str] | None = None) -> dict:
    """Describe an endpoint's errors in the spec: the common ones, plus extra ones by status."""
    descriptions = {
        401: "`unauthorized`: the token is missing or not valid.",
        422: "`invalid_request`: a value is missing or has the wrong format.",
        **(extra or {}),
    }
    return {status: {"model": Error, "description": text} for status, text in descriptions.items()}
