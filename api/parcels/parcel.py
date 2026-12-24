"""A parcel and the business rules about it. The rules live here and nowhere else."""

from dataclasses import dataclass
from datetime import date

from api.customers.models import Customer
from api.network.models import PickupPoint, Service
from api.parcels.models import AddressChangeOptions, ParcelStatus, TrackingEvent
from api.shared.errors import NotAllowedError
from api.shared.fields import Address

REASONS_TOO_LATE_TO_REDIRECT = {
    "out_for_delivery": "is already out for delivery",
    "delivered": "has already been delivered",
    "returned": "has been returned to the sender",
}


@dataclass
class Parcel:
    id: str
    customer_id: str
    sender: str
    status: ParcelStatus
    expected_delivery_date: date
    delivery_address: Address
    delivery_depot_id: str
    service: Service
    events: list[TrackingEvent]
    pickup_point_id: str | None = None

    def belongs_to(self, customer: Customer) -> bool:
        return self.customer_id == customer.id

    def is_late(self, today: date) -> bool:
        is_finished = self.status in ("delivered", "returned")
        return not is_finished and today > self.expected_delivery_date

    def address_change_options(self) -> AddressChangeOptions:
        """Whether the address can still be changed, without changing it."""
        country = self.delivery_address.country
        try:
            self._check_can_redirect()
        except NotAllowedError as refusal:
            return AddressChangeOptions(
                change_possible=False, reason_code=refusal.code, message=refusal.message, country=country
            )
        return AddressChangeOptions(
            change_possible=True,
            reason_code=None,
            message=f"The delivery address of parcel {self.id} can still be changed.",
            country=country,
        )

    def send_to_address(self, address: Address) -> None:
        self._check_can_redirect_to(address)
        self.delivery_address = address
        self.pickup_point_id = None

    def send_to_pickup_point(self, point: PickupPoint) -> None:
        self._check_can_redirect_to(point.address)
        self.delivery_address = point.address
        self.pickup_point_id = point.id

    def _check_can_redirect(self) -> None:
        """The rules that don't depend on where the parcel would go."""
        if self.status in REASONS_TOO_LATE_TO_REDIRECT:
            reason = REASONS_TOO_LATE_TO_REDIRECT[self.status]
            raise NotAllowedError(f"parcel_{self.status}", f"Parcel {self.id} {reason}.")

        if not self.service.address_change_allowed:
            raise NotAllowedError(
                "service_does_not_allow_change",
                f"The {self.service.name} service does not allow a change of delivery address.",
            )

    def _check_can_redirect_to(self, address: Address) -> None:
        self._check_can_redirect()
        if address.country != self.delivery_address.country:
            raise NotAllowedError(
                "different_country", "The new address must be in the same country as the current one."
            )
