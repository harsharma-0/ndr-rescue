import asyncio
import logging
import random
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import date
from typing import Any

import httpx

from .errors import TMSRejected, TMSUnavailable
from .models import Address, NDREvent, PincodeCheck, Shipment, Slot
from .ratelimit import RateLimiter, limiter_for

log = logging.getLogger(__name__)


class TMSClient:
    """Dellivery TMS API client.

    Reads and writes are retried on timeouts, dropped connections, 429 and 5xx.
    Every write needs an idempotency key, which stays the same across retries.
    That makes it safe to retry when a write succeeded but its response was lost.

    Logs hold the method, path and status only, never request or response bodies,
    because those contain names, phone numbers and addresses.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        limiter: RateLimiter | None = None,
        max_attempts: int = 6,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            transport=transport,
        )
        self._limiter = limiter or limiter_for(api_key)
        self._max_attempts = max_attempts
        self._sleep = sleep

    async def __aenter__(self) -> "TMSClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    # Reads

    async def iter_ndrs(
        self, status: str = "open", per_page: int = 50, background: bool = True
    ) -> AsyncIterator[NDREvent]:
        """Yield every NDR once, following next_page to the end.

        The feed can shift while we page through it, so an event may show up on
        two pages. Duplicates are skipped.
        """
        page: int | None = 1
        seen: set[str] = set()
        while page is not None:
            body = await self._request(
                "GET",
                "/v1/ndr",
                params={"status": status, "page": page, "per_page": per_page},
                background=background,
            )
            for item in body["data"]:
                event = NDREvent.model_validate(item)
                if event.ndr_id not in seen:
                    seen.add(event.ndr_id)
                    yield event
            next_page = body.get("next_page")
            if next_page is not None and next_page <= page:
                raise TMSUnavailable(f"NDR feed went from page {page} to {next_page}")
            page = next_page

    async def get_ndr(self, awb: str) -> NDREvent | None:
        body = await self._request("GET", "/v1/ndr", params={"awb": awb})
        return NDREvent.model_validate(body["data"][0]) if body["data"] else None

    async def get_shipment(self, awb: str) -> Shipment:
        return Shipment.model_validate(await self._request("GET", f"/v1/shipments/{awb}"))

    async def check_pincode(self, pincode: str) -> PincodeCheck:
        return PincodeCheck.model_validate(await self._request("GET", f"/v1/pincodes/{pincode}"))

    # Writes

    async def schedule_reattempt(
        self, awb: str, day: date, slot: Slot, note: str, *, idempotency_key: str
    ) -> Shipment:
        body = {"date": day.isoformat(), "slot": slot, "note": note}
        return await self._write(awb, "reattempt", body, idempotency_key)

    async def update_address(self, awb: str, address: Address, *, idempotency_key: str) -> Shipment:
        body = address.model_dump(exclude_none=True)
        return await self._write(awb, "address", body, idempotency_key)

    async def switch_to_prepaid(self, awb: str, *, idempotency_key: str) -> Shipment:
        return await self._write(awb, "payment-mode", {"mode": "prepaid"}, idempotency_key)

    async def confirm_rto(self, awb: str, reason: str, *, idempotency_key: str) -> Shipment:
        return await self._write(awb, "rto", {"reason": reason}, idempotency_key)

    async def opt_out(self, awb: str, *, idempotency_key: str) -> Shipment:
        return await self._write(awb, "opt-out", {}, idempotency_key)

    async def _write(
        self, awb: str, action: str, body: dict[str, Any], idempotency_key: str
    ) -> Shipment:
        if not idempotency_key:
            raise ValueError("TMS writes need an idempotency key")
        data = await self._request(
            "POST", f"/v1/shipments/{awb}/{action}", json=body, idempotency_key=idempotency_key
        )
        return Shipment.model_validate(data)

    # Transport

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        background: bool = False,
    ) -> dict[str, Any]:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        problem = ""
        for attempt in range(1, self._max_attempts + 1):
            await self._limiter.acquire(background)
            wait = self._backoff(attempt)
            try:
                response = await self._http.request(
                    method, path, params=params, json=json, headers=headers
                )
                if response.status_code < 400:
                    return response.json()
                if response.status_code == 429:
                    wait = _retry_after(response) or wait
                    self._limiter.pause(wait)
                elif response.status_code < 500:
                    raise _rejection(response)
                problem = f"HTTP {response.status_code}"
            except httpx.TransportError as exc:
                problem = type(exc).__name__
            except ValueError:
                # A success status with a cut-off body counts as a lost response.
                problem = "unreadable response"
            log.warning("TMS %s %s attempt %d failed: %s", method, path, attempt, problem)
            if attempt < self._max_attempts:
                await self._sleep(wait)
        raise TMSUnavailable(
            f"{method} {path} failed after {self._max_attempts} attempts: {problem}"
        )

    @staticmethod
    def _backoff(attempt: int) -> float:
        """0.5s, 1s, 2s... up to 8s, with jitter so clients do not retry in step."""
        ceiling = min(8.0, 0.5 * 2 ** (attempt - 1))
        return random.uniform(ceiling / 2, ceiling)


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return max(0.0, float(response.headers["Retry-After"]))
    except (KeyError, ValueError):
        return None


def _rejection(response: httpx.Response) -> TMSRejected:
    try:
        error = response.json()["error"]
        return TMSRejected(response.status_code, error["code"], error["message"])
    except (ValueError, KeyError, TypeError):
        return TMSRejected(response.status_code, "UNKNOWN", "Unrecognised error response")
