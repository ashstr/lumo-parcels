"""Who is calling? The bearer token decides."""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api.customers.models import Customer
from api.data.store import store
from api.shared.errors import UnauthorizedError

bearer = HTTPBearer(auto_error=False, description="The customer's token.")


def get_caller(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> Customer:
    customer = store.customers_by_token.get(credentials.credentials) if credentials else None
    if customer is None:
        raise UnauthorizedError("unauthorized", "The bearer token is missing or not valid.")
    request.state.caller = customer.id
    return customer


# An endpoint with a `caller: Caller` parameter needs a valid token.
Caller = Annotated[Customer, Depends(get_caller)]
