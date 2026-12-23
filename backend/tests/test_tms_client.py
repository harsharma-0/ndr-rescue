import logging
from datetime import date

import pytest

from app.tms import TMSClient, TMSRejected, TMSUnavailable, idempotency_key
from app.tms.models import Address
from app.tms.ratelimit import RateLimiter

from .fake_tms import FakeTMS, ndr

DAY = date(2026, 12, 24)


def make_client(fake: FakeTMS, sleeps: list | None = None) -> TMSClient:
    async def sleep(seconds: float) -> None:
        if sleeps is not None:
            sleeps.append(seconds)

    return TMSClient(
        "https://tms.test",
        "key",
        limiter=RateLimiter(),
        transport=fake.transport(),
        sleep=sleep,
    )


@pytest.mark.parametrize("fault", ["500", "lost", "cut"])
async def test_failed_write_is_retried_but_applied_once(fault):
    fake = FakeTMS([fault, fault])
    async with make_client(fake) as tms:
        result = await tms.schedule_reattempt("A1", DAY, "morning", "", idempotency_key="k1")
    assert result.status == "REATTEMPT_SCHEDULED"
    assert len(fake.requests) == 3
    assert {r.headers["Idempotency-Key"] for r in fake.requests} == {"k1"}
    assert len(fake.applied) == 1


async def test_same_key_after_giving_up_does_not_double_book():
    fake = FakeTMS(["lost"] * 6)
    async with make_client(fake) as tms:
        with pytest.raises(TMSUnavailable):
            await tms.schedule_reattempt("A1", DAY, "morning", "", idempotency_key="k1")
        await tms.schedule_reattempt("A1", DAY, "morning", "", idempotency_key="k1")
    assert len(fake.applied) == 1


async def test_rejection_is_not_retried():
    fake = FakeTMS()
    address = Address(line1="1 Road", city="Pune", pincode="999999")
    async with make_client(fake) as tms:
        with pytest.raises(TMSRejected) as caught:
            await tms.update_address("A1", address, idempotency_key="k1")
    assert caught.value.code == "NOT_SERVICEABLE"
    assert len(fake.requests) == 1


async def test_write_without_key_is_refused():
    fake = FakeTMS()
    async with make_client(fake) as tms:
        with pytest.raises(ValueError):
            await tms.opt_out("A1", idempotency_key="")
    assert fake.requests == []


async def test_retry_waits_and_grows():
    sleeps: list[float] = []
    async with make_client(FakeTMS(["500"] * 3), sleeps) as tms:
        await tms.opt_out("A1", idempotency_key="k1")
    assert [0.25 <= sleeps[0] <= 0.5, 0.5 <= sleeps[1] <= 1, 1 <= sleeps[2] <= 2] == [True] * 3


async def test_pagination_reads_every_page_and_skips_duplicates():
    pages = {
        1: {"data": [ndr(1), ndr(2)], "next_page": 2},
        2: {"data": [ndr(2), ndr(3)], "next_page": 3},
        3: {"data": [ndr(4)], "next_page": None},
    }
    async with make_client(FakeTMS([None, "500"], pages)) as tms:
        ids = [event.ndr_id async for event in tms.iter_ndrs()]
    assert ids == ["N1", "N2", "N3", "N4"]


async def test_pagination_stops_if_the_feed_loops():
    pages = {1: {"data": [ndr(1)], "next_page": 1}}
    async with make_client(FakeTMS(pages=pages)) as tms:
        with pytest.raises(TMSUnavailable):
            [event async for event in tms.iter_ndrs()]


async def test_logs_contain_no_customer_data(caplog):
    caplog.set_level(logging.DEBUG)
    address = Address(line1="42 Secret Lane", landmark="Temple", city="Pune", pincode="411001")
    async with make_client(FakeTMS(["500"])) as tms:
        await tms.update_address("A1", address, idempotency_key="k1")
    assert "attempt 1 failed" in caplog.text
    for private in ("Secret", "Temple", "411001"):
        assert private not in caplog.text


def test_idempotency_key_identifies_a_decision():
    morning = {"date": "2026-12-24", "slot": "morning"}
    key = idempotency_key("N1", "reattempt", morning)
    assert key == idempotency_key("N1", "reattempt", dict(reversed(morning.items())))
    assert key != idempotency_key("N1", "reattempt", {**morning, "slot": "evening"})
    # Changing back to an earlier choice is a new decision, not a duplicate.
    assert key != idempotency_key("N1", "reattempt", morning, revision=2)
