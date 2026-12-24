"""Lumo Parcels: a made-up delivery company. Run with: uv run uvicorn api.main:app"""

from typing import Annotated

from fastapi import Depends, FastAPI, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.exceptions import HTTPException

from api import errors, models
from api.errors import ApiError, NotFoundError, UnauthorizedError
from api.parcel import Parcel
from api.parcel_manager import ParcelManager
from api.request_log import log_request
from api.store import Store

app = FastAPI(
    title="Lumo Parcels API",
    version="1.0.0",
    description=(
        "Track parcels and change how they are delivered.\n\n"
        "Every request needs a customer's token: `Authorization: Bearer <token>`. "
        "The token decides who the caller is, and callers only see and change their own parcels.\n\n"
        "Every error has a stable `code` and a clear `message`."
    ),
    generate_unique_id_function=lambda route: route.name,
)
app.middleware("http")(log_request)
app.add_exception_handler(ApiError, errors.handle_api_error)
app.add_exception_handler(RequestValidationError, errors.handle_invalid_request)
app.add_exception_handler(HTTPException, errors.handle_http_error)

store = Store()
parcel_manager = ParcelManager(store)
bearer = HTTPBearer(auto_error=False, description="The customer's token.")


def get_caller(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> models.Customer:
    customer = store.customers_by_token.get(credentials.credentials) if credentials else None
    if customer is None:
        raise UnauthorizedError("unauthorized", "The bearer token is missing or not valid.")
    request.state.caller = customer.id
    return customer


Caller = Annotated[models.Customer, Depends(get_caller)]
ParcelId = Annotated[str, Path(description="The parcel ID.", examples=["LP-1006"])]


def error_docs(extra: dict[int, str] | None = None) -> dict:
    """Describe an endpoint's errors in the spec: the common ones, plus extra ones by status."""
    descriptions = {
        401: "`unauthorized`: the token is missing or not valid.",
        422: "`invalid_request`: a value is missing or has the wrong format.",
        **(extra or {}),
    }
    return {status: {"model": models.Error, "description": text} for status, text in descriptions.items()}


PARCEL_NOT_FOUND = "`parcel_not_found`: the parcel does not exist or is not the caller's."
DESTINATION_ERRORS = (
    "The parcel can't be sent somewhere else:\n"
    "- `parcel_out_for_delivery`, `parcel_delivered` or `parcel_returned`: its status no longer allows it.\n"
    "- `service_does_not_allow_change`: its delivery service does not allow it.\n"
    "- `different_country`: the new destination is in another country."
)


def parcel_fields(parcel: Parcel) -> dict:
    """The parcel's fields as the API shows them, for ParcelSummary and Parcel in models.py."""
    return {
        **vars(parcel),
        "service_code": parcel.service.code,
        "is_late": parcel.is_late(store.today),
    }


@app.get("/parcels", tags=["Parcels"], summary="List the caller's parcels", responses=error_docs())
def list_parcels(caller: Caller) -> list[models.ParcelSummary]:
    """All parcels on their way to the caller, and those already delivered or returned."""
    parcels = parcel_manager.list_parcels(caller)
    return [models.ParcelSummary(**parcel_fields(parcel)) for parcel in parcels]


@app.get(
    "/parcels/{parcel_id}", tags=["Parcels"], summary="Get a parcel", responses=error_docs({404: PARCEL_NOT_FOUND})
)
def get_parcel(parcel_id: ParcelId, caller: Caller) -> models.Parcel:
    """The parcel's status, delivery address, delivery depot and delivery service."""
    parcel = parcel_manager.get_parcel(parcel_id, caller)
    return models.Parcel(**parcel_fields(parcel))


@app.get(
    "/parcels/{parcel_id}/events",
    tags=["Parcels"],
    summary="Get a parcel's tracking history",
    responses=error_docs({404: PARCEL_NOT_FOUND}),
)
def list_parcel_events(parcel_id: ParcelId, caller: Caller) -> list[models.TrackingEvent]:
    """What has happened to the parcel and at which depot, oldest event first."""
    return parcel_manager.get_parcel(parcel_id, caller).events


@app.get(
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


@app.get(
    "/depots/{depot_id}",
    tags=["Network"],
    summary="Get a depot",
    responses=error_docs({404: "`depot_not_found`: the depot does not exist."}),
)
def get_depot(depot_id: Annotated[str, Path(examples=["D-ANT"])], caller: Caller) -> models.Depot:
    """The name and city of a depot where parcels are sorted or sent out for delivery."""
    if depot_id not in store.depots:
        raise NotFoundError("depot_not_found", f"Depot {depot_id} was not found.")
    return store.depots[depot_id]


@app.get(
    "/services/{service_code}",
    tags=["Network"],
    summary="Get a delivery service",
    responses=error_docs({404: "`service_not_found`: the service does not exist."}),
)
def get_service(service_code: Annotated[str, Path(examples=["EXP"])], caller: Caller) -> models.Service:
    """What a delivery service offers, including whether the delivery address can be changed."""
    if service_code not in store.services:
        raise NotFoundError("service_not_found", f"Service {service_code} was not found.")
    return store.services[service_code]


@app.get("/pickup-points", tags=["Network"], summary="Find pickup points", responses=error_docs())
def list_pickup_points(
    caller: Caller,
    postal_code: Annotated[
        str, Query(min_length=2, description="The postal code to search near.", examples=["3011 AB"])
    ],
    country: Annotated[models.Country, Query()],
) -> list[models.PickupPoint]:
    """Shops where a parcel can be collected, in the area that shares the first two characters of the postal code."""
    return [
        point
        for point in store.pickup_points.values()
        if point.address.country == country and point.address.postal_code[:2] == postal_code[:2]
    ]


@app.get("/customers/me", tags=["Customers"], summary="Get the caller's profile", responses=error_docs())
def get_my_profile(caller: Caller) -> models.Customer:
    """The name, email and home address of the customer the token belongs to."""
    return caller


@app.post(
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


@app.post(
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


@app.post(
    "/parcels/{parcel_id}/claims",
    tags=["Changes"],
    summary="Open a claim",
    status_code=201,
    responses=error_docs({404: PARCEL_NOT_FOUND}),
)
def create_claim(parcel_id: ParcelId, body: models.NewClaim, caller: Caller) -> models.Claim:
    """Report a late, damaged or lost parcel, so that Lumo Parcels looks into it."""
    return parcel_manager.open_claim(parcel_id, body, caller)
