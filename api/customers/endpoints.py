"""The endpoint about the customer who is calling."""

from fastapi import APIRouter

from api.customers.models import Customer
from api.shared.auth import Caller
from api.shared.error_docs import error_docs

router = APIRouter()


@router.get("/customers/me", tags=["Customers"], summary="Get the caller's profile", responses=error_docs())
def get_my_profile(caller: Caller) -> Customer:
    """The name, email and home address of the customer the token belongs to."""
    return caller
