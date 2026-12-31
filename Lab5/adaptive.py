import asyncio
from collections import deque
from contextlib import asynccontextmanager


# История ответов и текущий лимит для одного URL
class AdaptiveState:
    def __init__(self, initial_limit):
        self.limit = initial_limit
        self.history = deque(maxlen=20)
        self.active = 0
        self.changed = asyncio.Condition()

    # Ожидание свободного места для запроса к этому URL
    @asynccontextmanager
    async def slot(self, ceiling):
        async with self.changed:
            await self.changed.wait_for(
                lambda: self.active < min(self.limit, ceiling)
            )
            self.active += 1

        try:
            yield
        finally:
            async with self.changed:
                self.active -= 1
                self.changed.notify_all()

    # Обновление статистики и лимита после ответа
    def record(self, successful, elapsed_ms, ceiling):
        self.history.append((successful, elapsed_ms))
        if len(self.history) < 5:
            return

        success_rate, avg_ms = self.metrics()
        if success_rate < 0.70 or avg_ms > 2000:
            self.limit = max(1, self.limit - 1)
        elif success_rate >= 0.90 and avg_ms <= 500 and self.limit < ceiling:
            self.limit += 1

    # Показатели по скользящему окну
    def metrics(self):
        count = len(self.history)
        if count == 0:
            return 0.0, 0.0

        success_rate = sum(ok for ok, _ in self.history) / count
        avg_ms = sum(ms for _, ms in self.history) / count
        return success_rate, avg_ms

    # Статистика URL для ответа шлюза
    def snapshot(self, ceiling):
        success_rate, avg_ms = self.metrics()
        return {
            "success_rate": round(success_rate, 3),
            "avg_ms": round(avg_ms, 1),
            "adjusted_concurrency": min(self.limit, ceiling),
        }