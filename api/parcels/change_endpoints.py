"""Endpoints that change a parcel's delivery or open a claim."""

from fastapi import APIRouter

from api.parcels import models
from api.parcels.parcel_manager import parcel_manager
from api.parcels.shared_docs import DESTINATION_ERRORS, PARCEL_NOT_FOUND, ParcelId
from api.shared.auth import Caller
from api.shared.error_docs import error_docs

router = APIRouter()


@router.post(
    "/parcels/{parcel_id}/address-changes",
    tags=["Changes"],
    summary="Change the delivery address",
    status_code=201,
    responses=error_docs({404: PARCEL_NOT_FOUND, 409: DESTINATION_ERRORS}),
)
def create_address_change(
    parcel_id: ParcelId, body: models.NewAddressChange, caller: Caller
) -> models.AddressChange:
    """Send the parcel to another address. The change takes effect immediately.

    This is possible only if the parcel's service allows it and the parcel is not out for delivery,
    delivered or returned. The new address must be in the same country as the current one.
    """
    return parcel_manager.change_address(parcel_id, body, caller)


@router.post(
    "/parcels/{parcel_id}/pickup-requests",
    tags=["Changes"],
    summary="Send the parcel to a pickup point",
    status_code=201,
    responses=error_docs(
        {
            404: PARCEL_NOT_FOUND + "\n\n`pickup_point_not_found`: the pickup point does not exist.",
            409: DESTINATION_ERRORS,
        }
    ),
)
def create_pickup_request(
    parcel_id: ParcelId, body: models.NewPickupRequest, caller: Caller
) -> models.PickupRequest:
    """Send the parcel to a pickup point, where the customer collects it. The change takes effect immediately.

    The same conditions apply as for changing the delivery address.
    """
    return parcel_manager.request_pickup(parcel_id, body, caller)


@router.post(
    "/parcels/{parcel_id}/claims",
    tags=["Changes"],
    summary="Open a claim",
    status_code=201,
    responses=error_docs({404: PARCEL_NOT_FOUND}),
)
def create_claim(parcel_id: ParcelId, body: models.NewClaim, caller: Caller) -> models.Claim:
    """Report a late, damaged or lost parcel, so that Lumo Parcels looks into it."""
    return parcel_manager.open_claim(parcel_id, body, caller)
