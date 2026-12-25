"""The four parcels we ask about, with the right answers and the calls a developer would make.

Both come from docs/poc-design.md.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    parcel_id: str
    location: str | None
    change_possible: bool
    reason: str | None
    calls: tuple[str, ...]  # with the original API
    calls_with_options: tuple[str, ...]  # with the address-change options endpoint
    is_hidden: bool = False  # someone else's parcel, so the API answers 404

    def expected_calls(self, with_options: bool) -> tuple[str, ...]:
        return self.calls_with_options if with_options else self.calls


SCENARIOS = {
    scenario.parcel_id: scenario
    for scenario in [
        Scenario(
            parcel_id="LP-1001",
            location="Utrecht",
            change_possible=True,
            reason=None,
            calls=("/parcels/LP-1001", "/parcels/LP-1001/events", "/depots/D-UTR", "/services/STD"),
            calls_with_options=(
                "/parcels/LP-1001/events",
                "/depots/D-UTR",
                "/parcels/LP-1001/address-change-options",
            ),
        ),
        Scenario(
            parcel_id="LP-1002",
            location="Rotterdam",
            change_possible=False,
            reason="status",
            calls=("/parcels/LP-1002/events", "/depots/D-RTM"),
            calls_with_options=("/parcels/LP-1002/events", "/depots/D-RTM"),
        ),
        Scenario(
            parcel_id="LP-1003",
            location="Utrecht",
            change_possible=False,
            reason="service",
            calls=("/parcels/LP-1003", "/parcels/LP-1003/events", "/depots/D-UTR", "/services/ECO"),
            calls_with_options=(
                "/parcels/LP-1003/events",
                "/depots/D-UTR",
                "/parcels/LP-1003/address-change-options",
            ),
        ),
        Scenario(
            parcel_id="LP-1004",
            location=None,
            change_possible=False,
            reason="not_found",
            calls=("/parcels/LP-1004",),
            calls_with_options=("/parcels/LP-1004",),
            is_hidden=True,
        ),
    ]
}
