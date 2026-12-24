"""Lumo Parcels: a made-up delivery company. Run with: uv run uvicorn api.main:app

This file only puts the API together. The endpoints are in the folder of their topic.
"""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from api.customers import endpoints as customer_endpoints
from api.network import endpoints as network_endpoints
from api.parcels import change_endpoints, options_endpoint, read_endpoints
from api.shared import errors
from api.shared.request_log import log_request
from api.shared.settings import ADDRESS_CHANGE_OPTIONS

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
app.add_exception_handler(errors.ApiError, errors.handle_api_error)
app.add_exception_handler(RequestValidationError, errors.handle_invalid_request)
app.add_exception_handler(HTTPException, errors.handle_http_error)

app.include_router(read_endpoints.router)
if ADDRESS_CHANGE_OPTIONS:
    app.include_router(options_endpoint.router)
app.include_router(network_endpoints.router)
app.include_router(customer_endpoints.router)
app.include_router(change_endpoints.router)
