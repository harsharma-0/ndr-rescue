import json
from collections import deque

import httpx


class FakeTMS:
    """In-memory TMS that fails on demand.

    `faults` is consumed one per request:
      "500"   fail before doing anything
      "lost"  apply the request, then drop the response
      "cut"   apply the request, then return a broken body
      "429"   rate limited, Retry-After: 7
      None    behave
    """

    def __init__(self, faults=(), pages=None):
        self.faults = deque(faults)
        self.pages = pages or {}
        self.requests: list[httpx.Request] = []
        self.applied: list[tuple[str, dict]] = []
        self._replies: dict[str, dict] = {}

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        fault = self.faults.popleft() if self.faults else None
        if fault == "500":
            return httpx.Response(500, json={"error": {"code": "INTERNAL", "message": "x"}})
        if fault == "429":
            return httpx.Response(429, headers={"Retry-After": "7"}, json={})
        reply = self._apply(request)
        if fault == "lost":
            raise httpx.ReadTimeout("response lost", request=request)
        if fault == "cut":
            return httpx.Response(200, text='{"awb": "A1", "sta')
        return reply

    def _apply(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json=self.pages[int(request.url.params["page"])])
        body = json.loads(request.content)
        if body.get("pincode") == "999999":
            error = {"code": "NOT_SERVICEABLE", "message": "We do not deliver to this pincode"}
            return httpx.Response(422, json={"error": error})
        key = request.headers.get("Idempotency-Key")
        if key not in self._replies:
            self.applied.append((request.url.path, body))
            self._replies[key] = {
                "awb": "A1",
                "status": "REATTEMPT_SCHEDULED",
                "payment_mode": "COD",
                "address": {"line1": "1 Road", "city": "Pune", "pincode": "411001"},
            }
        return httpx.Response(200, json=self._replies[key])


def ndr(number: int) -> dict:
    return {
        "ndr_id": f"N{number}",
        "awb": f"A{number}",
        "brand": "Plum",
        "reason_code": "ADDRESS_ISSUE",
        "attempt_no": 1,
        "attempted_at": "2026-12-23T10:00:00Z",
        "payment_mode": "COD",
        "cod_amount": 399,
        "customer": {"name": "Asha Rao", "phone": "9000000001", "preferred_language": None},
        "address": {"line1": "1 Road", "city": "Pune", "pincode": "411001"},
    }
