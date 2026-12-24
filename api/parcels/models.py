"""What goes in and out of the parcel endpoints. The rules are in parcel.py.

The examples must not give away the answer to a benchmark scenario, so they use other records.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from api.shared.fields import Address, Country, Text

ParcelStatus = Literal["in_transit", "at_depot", "out_for_delivery", "delivered", "returned"]


class ParcelSummary(BaseModel):
    id: str = Field(examples=["LP-1006"])
    sender: str = Field(description="The shop that sent the parcel.", examples=["Wool Harbour"])
    status: ParcelStatus = Field(description="The parcel's current status.", examples=["in_transit"])
    expected_delivery_date: date = Field(
        description="The delivery date given when the parcel was sent.", examples=["2026-12-15"]
    )
    is_late: bool = Field(
        description="True if the expected delivery date has passed and the parcel "
        "has not been delivered or returned.",
        examples=[False],
    )


class Parcel(ParcelSummary):
    delivery_address: Address = Field(description="Where the parcel will be delivered.")
    pickup_point_id: str | None = Field(
        default=None,
        description="The pickup point the parcel is going to, or null for delivery to an address.",
        examples=[None],
    )
    delivery_depot_id: str = Field(
        description="The depot that makes the final delivery. The parcel may not have arrived there yet: "
        "the tracking events show where it has been. See GET /depots/{depot_id}.",
        examples=["D-RTM"],
    )
    service_code: str = Field(
        description="The delivery service the sender chose. See GET /services/{service_code}.", examples=["EXP"]
    )


class TrackingEvent(BaseModel):
    time: datetime = Field(examples=["2026-12-15T01:30:00+01:00"])
    type: Literal[
        "accepted", "arrived_at_depot", "departed_depot", "delayed", "out_for_delivery", "delivered", "returned"
    ] = Field(examples=["arrived_at_depot"])
    depot_id: str | None = Field(
        description="The depot where the event happened, or null if it was not at a depot. "
        "See GET /depots/{depot_id}.",
        examples=["D-ANT"],
    )
    description: str = Field(examples=["Arrived at the depot."])


class AddressChangeOptions(BaseModel):
    change_possible: bool = Field(
        description="Whether the delivery address can be changed at this moment.", examples=[True]
    )
    reason_code: (
        Literal[
            "parcel_out_for_delivery", "parcel_delivered", "parcel_returned", "service_does_not_allow_change"
        ]
        | None
    ) = Field(
        description="Why a change is not possible, or null if it is. "
        "The same code as the error from POST /parcels/{parcel_id}/address-changes.",
        examples=[None],
    )
    message: str = Field(
        description="The answer in plain words.",
        examples=["The delivery address of parcel LP-1006 can still be changed."],
    )
    country: Country = Field(
        description="The country the new address must be in, as a two-letter code (ISO 3166-1)."
    )


class NewAddressChange(BaseModel):
    new_address: Address = Field(description="The full new delivery address.")


class AddressChange(NewAddressChange):
    id: str = Field(examples=["AC-1"])
    parcel_id: str = Field(examples=["LP-1006"])
    created_at: datetime


class NewPickupRequest(BaseModel):
    pickup_point_id: str = Field(description="An ID from GET /pickup-points.", examples=["PP-01"])


class PickupRequest(NewPickupRequest):
    id: str = Field(examples=["PR-1"])
    parcel_id: str = Field(examples=["LP-1006"])
    created_at: datetime


class NewClaim(BaseModel):
    reason: Literal["late", "damaged", "lost"] = Field(examples=["damaged"])
    description: Text = Field(
        description="What happened, in the customer's words.", examples=["The box was wet and the lamp is broken."]
    )


class Claim(NewClaim):
    id: str = Field(examples=["CL-1"])
    parcel_id: str = Field(examples=["LP-1005"])
    created_at: datetime
