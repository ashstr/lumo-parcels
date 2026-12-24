"""What the API shows about depots, delivery services and pickup points.

The examples must not give away the answer to a benchmark scenario, so they use other records.
"""

from pydantic import BaseModel, Field

from api.shared.fields import Address, Country
from api.shared.settings import ADDRESS_CHANGE_OPTIONS

# Where the spec sends a reader who wants to know whether the parcel's status allows a change.
WHERE_TO_CHECK_STATUS = (
    "GET /parcels/{parcel_id}/address-change-options"
    if ADDRESS_CHANGE_OPTIONS
    else "POST /parcels/{parcel_id}/address-changes"
)


class Depot(BaseModel):
    id: str = Field(examples=["D-ANT"])
    name: str = Field(examples=["Antwerp Delivery Depot"])
    city: str = Field(examples=["Antwerp"])
    country: Country


class Service(BaseModel):
    code: str = Field(examples=["EXP"])
    name: str = Field(examples=["Express"])
    description: str = Field(examples=["Delivery on the next working day."])
    address_change_allowed: bool = Field(
        description="Whether this service allows the delivery address to be changed after sending. "
        f"The parcel's status can still prevent it: see {WHERE_TO_CHECK_STATUS}.",
        examples=[True],
    )


class PickupPoint(BaseModel):
    id: str = Field(examples=["PP-01"])
    name: str = Field(examples=["Bakery De Korenaar"])
    address: Address
