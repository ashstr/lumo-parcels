"""Endpoints that look up depots, delivery services and pickup points."""

from typing import Annotated

from fastapi import APIRouter, Path, Query

from api.data.store import store
from api.network.models import Depot, PickupPoint, Service
from api.shared.auth import Caller
from api.shared.error_docs import error_docs
from api.shared.errors import NotFoundError
from api.shared.fields import Country

router = APIRouter()


@router.get(
    "/depots/{depot_id}",
    tags=["Network"],
    summary="Get a depot",
    responses=error_docs({404: "`depot_not_found`: the depot does not exist."}),
)
def get_depot(depot_id: Annotated[str, Path(examples=["D-ANT"])], caller: Caller) -> Depot:
    """The name and city of a depot where parcels are sorted or sent out for delivery."""
    if depot_id not in store.depots:
        raise NotFoundError("depot_not_found", f"Depot {depot_id} was not found.")
    return store.depots[depot_id]


@router.get(
    "/services/{service_code}",
    tags=["Network"],
    summary="Get a delivery service",
    responses=error_docs({404: "`service_not_found`: the service does not exist."}),
)
def get_service(service_code: Annotated[str, Path(examples=["EXP"])], caller: Caller) -> Service:
    """What a delivery service offers, including whether the delivery address can be changed."""
    if service_code not in store.services:
        raise NotFoundError("service_not_found", f"Service {service_code} was not found.")
    return store.services[service_code]


@router.get("/pickup-points", tags=["Network"], summary="Find pickup points", responses=error_docs())
def list_pickup_points(
    caller: Caller,
    postal_code: Annotated[
        str, Query(min_length=2, description="The postal code to search near.", examples=["3011 AB"])
    ],
    country: Annotated[Country, Query()],
) -> list[PickupPoint]:
    """Shops where a parcel can be collected, in the area that shares the first two characters of the postal code."""
    return [
        point
        for point in store.pickup_points.values()
        if point.address.country == country and point.address.postal_code[:2] == postal_code[:2]
    ]
