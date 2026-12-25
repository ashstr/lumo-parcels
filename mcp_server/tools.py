"""The tools: one method for each thing a customer may want.

An agent sees each method's name, docstring and arguments. The tools return facts from the API.
They never say whether a change is possible: only the API decides that.
"""

from typing import Annotated

from pydantic import Field

from mcp_server.api_client import LumoApi
from mcp_server.models import (
    Address,
    AddressChange,
    Claim,
    ClaimReason,
    Country,
    Depot,
    LastSeen,
    ParcelId,
    ParcelOverview,
    ParcelSummary,
    PickupPoint,
    PickupRequest,
    Service,
)


class ParcelTools:
    def __init__(self, api: LumoApi):
        self.api = api

    # Tools that only look

    def get_parcel_overview(self, parcel_id: ParcelId) -> ParcelOverview:
        """Everything known about one parcel: its status, where it was last seen, its delivery address
        and its delivery service."""
        parcel = self.api.get("parcels", parcel_id)
        latest_event = self.api.get("parcels", parcel_id, "events")[-1]
        final_depot = self._get_depot(parcel["delivery_depot_id"])

        if latest_event["depot_id"] is None:
            last_depot = None
        elif latest_event["depot_id"] == parcel["delivery_depot_id"]:
            last_depot = final_depot
        else:
            last_depot = self._get_depot(latest_event["depot_id"])

        return ParcelOverview(
            id=parcel["id"],
            status=parcel["status"],
            is_late=parcel["is_late"],
            expected_delivery_date=parcel["expected_delivery_date"],
            last_seen=LastSeen(
                time=latest_event["time"], what_happened=latest_event["description"], depot=last_depot
            ),
            delivery_address=parcel["delivery_address"],
            final_delivery_depot=final_depot,
            service=Service(**self.api.get("services", parcel["service_code"])),
        )

    def list_my_parcels(self) -> list[ParcelSummary]:
        """The customer's parcels, in short."""
        return [ParcelSummary(**parcel) for parcel in self.api.get("parcels")]

    def find_pickup_points(
        self,
        postal_code: Annotated[str, Field(description="The postal code to search near, for example 3011 AB.")],
        country: Country,
    ) -> list[PickupPoint]:
        """Shops near a postal code where a parcel can be collected."""
        points = self.api.get("pickup-points", postal_code=postal_code, country=country)
        return [PickupPoint(**point) for point in points]

    # Tools that change something

    # The next two docstrings are the API's own descriptions, word for word. A test compares them.

    def change_delivery_address(
        self, parcel_id: ParcelId, new_address: Annotated[Address, Field(description="The full new delivery address.")]
    ) -> AddressChange:
        """Send the parcel to another address. The change takes effect immediately.

        This is possible only if the parcel's service allows it and the parcel is not out for delivery,
        delivered or returned. The new address must be in the same country as the current one.
        """
        body = {"new_address": new_address.model_dump()}
        return AddressChange(**self.api.post("parcels", parcel_id, "address-changes", body=body))

    def send_to_pickup_point(
        self, parcel_id: ParcelId, pickup_point_id: Annotated[str, Field(description="An ID from find_pickup_points.")]
    ) -> PickupRequest:
        """Send the parcel to a pickup point, where the customer collects it. The change takes effect immediately.

        The same conditions apply as for changing the delivery address.
        """
        body = {"pickup_point_id": pickup_point_id}
        return PickupRequest(**self.api.post("parcels", parcel_id, "pickup-requests", body=body))

    def open_claim(
        self,
        parcel_id: ParcelId,
        reason: ClaimReason,
        description: Annotated[str, Field(description="What happened, in the customer's words.")],
    ) -> Claim:
        """Report a late, damaged or lost parcel, so that Lumo Parcels looks into it."""
        body = {"reason": reason, "description": description}
        return Claim(**self.api.post("parcels", parcel_id, "claims", body=body))

    def _get_depot(self, depot_id: str) -> Depot:
        return Depot(**self.api.get("depots", depot_id))
