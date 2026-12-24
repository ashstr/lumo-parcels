"""The one endpoint that is not in the original API. See LUMO_ADDRESS_CHANGE_OPTIONS in the README."""

from fastapi import APIRouter

from api.parcels import models
from api.parcels.parcel_manager import parcel_manager
from api.parcels.shared_docs import PARCEL_NOT_FOUND, ParcelId
from api.shared.auth import Caller
from api.shared.error_docs import error_docs

router = APIRouter()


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
