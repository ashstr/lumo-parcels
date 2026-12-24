"""Field types that several topics use."""

from typing import Annotated

from pydantic import BaseModel, Field

Country = Annotated[
    str, Field(pattern="^[A-Z]{2}$", description="Two-letter country code (ISO 3166-1).", examples=["NL"])
]
Text = Annotated[str, Field(min_length=1)]


class Address(BaseModel):
    street: Text = Field(description="Street and house number.", examples=["Lindelaan 12"])
    postal_code: Text = Field(examples=["3011 AB"])
    city: Text = Field(examples=["Rotterdam"])
    country: Country
