"""What the API shows about a customer.

The examples must not give away the answer to a benchmark scenario, so they use other records.
"""

from pydantic import BaseModel, Field

from api.shared.fields import Address


class Customer(BaseModel):
    id: str = Field(examples=["C-100"])
    name: str = Field(examples=["Mila Verbeek"])
    email: str = Field(examples=["mila@example.com"])
    address: Address = Field(description="The customer's home address.")
