import asyncio

from app.tms import TMSClient
from app.tms.ratelimit import RateLimiter, limiter_for

from .fake_tms import FakeTMS


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds
        await asyncio.sleep(0)


def make_limiter(clock: Clock, **kwargs) -> RateLimiter:
    return RateLimiter(clock=clock, sleep=clock.sleep, **kwargs)


async def test_never_exceeds_the_limit_in_any_window():
    clock = Clock()
    limiter = make_limiter(clock, limit=28)
    sent = []
    for _ in range(100):
        await limiter.acquire()
        sent.append(clock.now)
        clock.now += 0.1
    # The tolerance only covers floating-point rounding.
    assert all(sent[i + 28] - sent[i] >= 60 - 1e-6 for i in range(len(sent) - 28))


async def test_background_work_leaves_room_for_live_chats():
    clock = Clock()
    limiter = make_limiter(clock, limit=28, background_limit=20)
    for _ in range(20):
        await limiter.acquire(background=True)
    for _ in range(8):
        await limiter.acquire()
    assert clock.now == 0
    await limiter.acquire(background=True)
    assert clock.now >= 60


async def test_429_pauses_every_caller():
    clock = Clock()
    limiter = make_limiter(clock)
    fake = FakeTMS(["429"])

    async def no_sleep(_: float) -> None:
        pass

    async with TMSClient(
        "https://tms.test", "key", limiter=limiter, transport=fake.transport(), sleep=no_sleep
    ) as tms:
        await tms.opt_out("A1", idempotency_key="k1")
    assert clock.now >= 7
    assert len(fake.applied) == 1


def test_clients_with_the_same_key_share_a_limiter():
    assert limiter_for("key-a") is limiter_for("key-a")
    assert limiter_for("key-a") is not limiter_for("key-b")
