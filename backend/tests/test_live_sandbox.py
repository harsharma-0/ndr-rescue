"""Checks against the real sandbox. Run with: pytest -m live"""

import os
from uuid import uuid4

import httpx
import pytest

from app.scheduling import bookable_dates, today_ist
from app.tms import TMSClient

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.getenv("TMS_API_KEY"), reason="TMS_API_KEY is not set"),
]


class LoseFirstWrite(httpx.AsyncBaseTransport):
    """Let the first successful write reach the TMS, then drop its response."""

    def __init__(self):
        self._real = httpx.AsyncHTTPTransport()
        self.lost = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        response = await self._real.handle_async_request(request)
        if request.method == "POST" and response.status_code == 200 and not self.lost:
            await response.aread()
            self.lost += 1
            raise httpx.ReadTimeout("response lost", request=request)
        return response

    async def aclose(self) -> None:
        await self._real.aclose()


def client(**kwargs) -> TMSClient:
    base_url = os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net")
    return TMSClient(base_url, os.environ["TMS_API_KEY"], **kwargs)


async def test_lost_response_books_only_once():
    transport = LoseFirstWrite()
    async with client(transport=transport) as tms:
        created = await tms._request(
            "POST",
            "/v1/sandbox/ndr",
            json={
                "reason_code": "CUSTOMER_NOT_REACHABLE",
                "language": "en",
                "customer_name": "Test Customer",
            },
        )
        awb = created["awb"]
        day = bookable_dates(today_ist())[-1]
        await tms.schedule_reattempt(awb, day, "morning", "test", idempotency_key=str(uuid4()))
        shipment = await tms.get_shipment(awb)
    assert transport.lost == 1
    assert [e.event for e in shipment.timeline].count("REATTEMPT_SCHEDULED") == 1
    assert shipment.next_attempt and shipment.next_attempt.date == day


async def test_full_feed_is_read_within_the_rate_limit(caplog):
    async with client() as tms:
        ids = [event.ndr_id async for event in tms.iter_ndrs(background=False)]
    assert len(ids) == len(set(ids)) >= 1900
    assert "HTTP 429" not in caplog.text
