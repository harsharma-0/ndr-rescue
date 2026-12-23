from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

Slot = Literal["morning", "afternoon", "evening"]


class Customer(BaseModel):
    name: str
    phone: str
    preferred_language: str | None = None


class Address(BaseModel):
    line1: str
    landmark: str | None = None
    city: str
    pincode: str


class NDREvent(BaseModel):
    ndr_id: str
    awb: str
    brand: str
    reason_code: str
    courier_remark: str | None = None
    attempt_no: int
    attempted_at: datetime
    payment_mode: str
    cod_amount: float
    customer: Customer
    address: Address
    status: str | None = None


class NextAttempt(BaseModel):
    date: date
    slot: Slot


class TimelineEvent(BaseModel):
    at: datetime
    event: str
    detail: str = ""


class Shipment(BaseModel):
    """Returned by reads and writes. Write responses have no timeline."""

    awb: str
    status: str
    payment_mode: str
    address: Address
    next_attempt: NextAttempt | None = None
    payment_link: str | None = None
    opted_out: bool = False
    timeline: list[TimelineEvent] = []


class PincodeCheck(BaseModel):
    pincode: str
    valid: bool
    serviceable: bool
