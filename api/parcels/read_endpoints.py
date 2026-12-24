"""Endpoints that look at parcels and change nothing."""

from fastapi import APIRouter

from api.data.store import store
from api.parcels import models
from api.parcels.parcel import Parcel
from api.parcels.parcel_manager import parcel_manager
from api.parcels.shared_docs import PARCEL_NOT_FOUND, ParcelId
from api.shared.auth import Caller
from api.shared.error_docs import error_docs

router = APIRouter()


def parcel_fields(parcel: Parcel) -> dict:
    """The parcel's fields as the API shows them, for ParcelSummary and Parcel in models.py."""
    return {
        **vars(parcel),
        "service_code": parcel.service.code,
        "is_late": parcel.is_late(store.today),
    }


@router.get("/parcels", tags=["Parcels"], summary="List the caller's parcels", responses=error_docs())
def list_parcels(caller: Caller) -> list[models.ParcelSummary]:
    """All parcels on their way to the caller, and those already delivered or returned."""
    parcels = parcel_manager.list_parcels(caller)
    return [models.ParcelSummary(**parcel_fields(parcel)) for parcel in parcels]


@router.get(
    "/parcels/{parcel_id}", tags=["Parcels"], summary="Get a parcel", responses=error_docs({404: PARCEL_NOT_FOUND})
)
def get_parcel(parcel_id: ParcelId, caller: Caller) -> models.Parcel:
    """The parcel's status, delivery address, delivery depot and delivery service."""
    parcel = parcel_manager.get_parcel(parcel_id, caller)
    return models.Parcel(**parcel_fields(parcel))


@router.get(
    "/parcels/{parcel_id}/events",
    tags=["Parcels"],
    summary="Get a parcel's tracking history",
    responses=error_docs({404: PARCEL_NOT_FOUND}),
)
def list_parcel_events(parcel_id: ParcelId, caller: Caller) -> list[models.TrackingEvent]:
    """What has happened to the parcel and at which depot, oldest event first."""
    return parcel_manager.get_parcel(parcel_id, caller).events


@router.get(
    "/parcels/{parcel_id}/address-change-options",
    tags=["Parcels"],
    summary="Check whether the delivery address can be changed",
    responses=error_docs({404: PARCEL_NOT_FOUND}),
)
def get_address_change_options(parcel_id: ParcelId, caller: Caller) -> models.AddressChangeOptions:
    """Whether the delivery address can still be changed, and if not, why. This does not change anything.

    The answer depends on the parcel's status and its delivery service. A new address must also be in
    the given country.
    """
    return parcel_manager.get_parcel(parcel_id, caller).address_change_options()
