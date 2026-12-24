"""Parts of the OpenAPI spec that several parcel endpoints use."""

from typing import Annotated

from fastapi import Path

ParcelId = Annotated[str, Path(description="The parcel ID.", examples=["LP-1006"])]

PARCEL_NOT_FOUND = "`parcel_not_found`: the parcel does not exist or is not the caller's."
DESTINATION_ERRORS = (
    "The parcel can't be sent somewhere else:\n"
    "- `parcel_out_for_delivery`, `parcel_delivered` or `parcel_returned`: its status no longer allows it.\n"
    "- `service_does_not_allow_change`: its delivery service does not allow it.\n"
    "- `different_country`: the new destination is in another country."
)
