"""What a customer can do with their parcels."""

from api.customers.models import Customer
from api.data.store import Store, store
from api.parcels.models import (
    AddressChange,
    Claim,
    NewAddressChange,
    NewClaim,
    NewPickupRequest,
    PickupRequest,
)
from api.parcels.parcel import Parcel
from api.shared.errors import NotFoundError


class ParcelManager:
    def __init__(self, store: Store):
        self.store = store

    def list_parcels(self, customer: Customer) -> list[Parcel]:
        return [parcel for parcel in self.store.parcels.values() if parcel.belongs_to(customer)]

    def get_parcel(self, parcel_id: str, customer: Customer) -> Parcel:
        """Another customer's parcel gives the same error as one that doesn't exist."""
        parcel = self.store.parcels.get(parcel_id)
        if parcel is None or not parcel.belongs_to(customer):
            raise NotFoundError("parcel_not_found", f"Parcel {parcel_id} was not found.")
        return parcel

    def change_address(self, parcel_id: str, request: NewAddressChange, customer: Customer) -> AddressChange:
        parcel = self.get_parcel(parcel_id, customer)
        parcel.send_to_address(request.new_address)

        change = AddressChange(
            id=f"AC-{len(self.store.address_changes) + 1}",
            parcel_id=parcel.id,
            created_at=self.store.now,
            new_address=request.new_address,
        )
        self.store.address_changes.append(change)
        return change

    def request_pickup(self, parcel_id: str, request: NewPickupRequest, customer: Customer) -> PickupRequest:
        parcel = self.get_parcel(parcel_id, customer)
        point = self.store.pickup_points.get(request.pickup_point_id)
        if point is None:
            raise NotFoundError(
                "pickup_point_not_found", f"Pickup point {request.pickup_point_id} was not found."
            )
        parcel.send_to_pickup_point(point)

        pickup = PickupRequest(
            id=f"PR-{len(self.store.pickup_requests) + 1}",
            parcel_id=parcel.id,
            created_at=self.store.now,
            pickup_point_id=point.id,
        )
        self.store.pickup_requests.append(pickup)
        return pickup

    def open_claim(self, parcel_id: str, request: NewClaim, customer: Customer) -> Claim:
        parcel = self.get_parcel(parcel_id, customer)

        claim = Claim(
            id=f"CL-{len(self.store.claims) + 1}",
            parcel_id=parcel.id,
            created_at=self.store.now,
            reason=request.reason,
            description=request.description,
        )
        self.store.claims.append(claim)
        return claim


parcel_manager = ParcelManager(store)  # used by all parcel endpoints
