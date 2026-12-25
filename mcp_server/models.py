"""What goes in and out of the tools: facts from the API, never a conclusion.

The examples must not give away the answer to a benchmark scenario, so they use other records.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

ParcelId = Annotated[str, Field(description="The parcel ID, for example LP-1006.")]
Country = Annotated[str, Field(description="Two-letter country code (ISO 3166-1), for example NL.")]
ClaimReason = Literal["late", "damaged", "lost"]


class Address(BaseModel):
    street: str = Field(description="Street and house number.")
    postal_code: str
    city: str
    country: Country


class Depot(BaseModel):
    name: str
    city: str


class LastSeen(BaseModel):
    """The parcel's latest tracking event."""

    time: datetime
    what_happened: str
    depot: Depot | None = Field(description="Where it happened, or null if it was not at a depot.")


class Service(BaseModel):
    name: str
    description: str
    address_change_allowed: bool = Field(
        description="Whether this service allows the delivery address to be changed after sending."
    )


class ParcelOverview(BaseModel):
    id: str
    status: str
    is_late: bool
    expected_delivery_date: date
    last_seen: LastSeen
    delivery_address: Address
    final_delivery_depot: Depot = Field(
        description="The depot that makes the final delivery. The parcel may not have arrived there yet."
    )
    service: Service


class ParcelSummary(BaseModel):
    id: str
    sender: str
    status: str
    expected_delivery_date: date
    is_late: bool


class PickupPoint(BaseModel):
    id: str
    name: str
    address: Address


class AddressChange(BaseModel):
    id: str
    parcel_id: str
    new_address: Address


class PickupRequest(BaseModel):
    id: str
    parcel_id: str
    pickup_point_id: str


class Claim(BaseModel):
    id: str
    parcel_id: str
    reason: ClaimReason
    description: str
