"""Token-bucket rate limiter math — deterministic via an injected clock (no sleeps)."""
from recon.active import RateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def advance(self, secs: float) -> None:
        self.t += secs


def test_bucket_starts_full_then_denies_when_drained():
    clock = FakeClock()
    rl = RateLimiter(60, capacity=5, clock=clock)  # 1 token/sec, burst 5
    assert all(rl.try_acquire() for _ in range(5))  # burst capacity
    assert not rl.try_acquire()  # drained -> denied


def test_bucket_refills_over_time_at_the_rate():
    clock = FakeClock()
    rl = RateLimiter(60, capacity=5, clock=clock)  # 1 token/sec
    for _ in range(5):
        rl.try_acquire()
    assert not rl.try_acquire()
    clock.advance(3)  # 3 seconds -> 3 tokens back
    assert rl.try_acquire() and rl.try_acquire() and rl.try_acquire()
    assert not rl.try_acquire()  # only 3 refilled


def test_refill_capped_at_capacity():
    clock = FakeClock()
    rl = RateLimiter(60, capacity=5, clock=clock)
    clock.advance(1000)  # long idle
    assert sum(rl.try_acquire() for _ in range(10)) == 5  # never exceeds capacity
