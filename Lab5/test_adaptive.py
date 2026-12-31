import asyncio

from adaptive import AdaptiveState


def test_limit_stays_unchanged_before_five_responses():
    state = AdaptiveState(initial_limit=3)

    for _ in range(4):
        state.record(successful=False, elapsed_ms=300, ceiling=3)

    assert state.limit == 3


def test_limit_decreases_when_errors_exceed_30_percent():
    state = AdaptiveState(initial_limit=3)

    for _ in range(7):
        state.record(successful=True, elapsed_ms=100, ceiling=3)
    for _ in range(3):
        state.record(successful=False, elapsed_ms=100, ceiling=3)

    assert state.limit == 3  # Ровно 30% ошибок.

    state.record(successful=False, elapsed_ms=100, ceiling=3)
    assert state.limit == 2

    for _ in range(6):
        state.record(successful=False, elapsed_ms=100, ceiling=3)

    assert state.limit == 1


def test_limit_decreases_when_successful_responses_are_slow():
    state = AdaptiveState(initial_limit=3)

    for _ in range(5):
        state.record(successful=True, elapsed_ms=2500, ceiling=3)

    assert state.limit == 2


def test_limit_recovers_but_stays_within_ceiling():
    state = AdaptiveState(initial_limit=3)

    for _ in range(7):
        state.record(successful=False, elapsed_ms=300, ceiling=3)
    assert state.limit == 1

    for _ in range(25):
        state.record(successful=True, elapsed_ms=100, ceiling=3)

    assert state.limit == 3
    assert len(state.history) == 20
    assert state.metrics() == (1.0, 100.0)


def test_statistics_are_independent_for_different_urls():
    unstable = AdaptiveState(initial_limit=3)
    healthy = AdaptiveState(initial_limit=3)

    for _ in range(7):
        unstable.record(successful=False, elapsed_ms=300, ceiling=3)
        healthy.record(successful=True, elapsed_ms=50, ceiling=3)

    assert unstable.limit == 1
    assert healthy.limit == 3
    assert healthy.metrics() == (1.0, 50.0)


def test_slot_enforces_reduced_limit():
    async def simulate_requests():
        state = AdaptiveState(initial_limit=3)
        for _ in range(7):
            state.record(successful=False, elapsed_ms=300, ceiling=3)

        peak = 0

        async def pretend_request():
            nonlocal peak

            async with state.slot(ceiling=3):
                peak = max(peak, state.active)
                await asyncio.sleep(0)

        await asyncio.gather(*(pretend_request() for _ in range(5)))

        assert peak == 1
        assert state.active == 0

    asyncio.run(simulate_requests())