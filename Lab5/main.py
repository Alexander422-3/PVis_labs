import asyncio
from time import perf_counter
from typing import Literal
from uuid import uuid4

import aiohttp
from fastapi import FastAPI
from pydantic import AnyHttpUrl, BaseModel, Field
from adaptive import AdaptiveState


app = FastAPI(title="Асинхронный шлюз")
app.state.adaptive_by_url = {}

# Параметры запроса к шлюзу
class AggregateRequest(BaseModel):
    urls: list[AnyHttpUrl] = Field(min_length=1)
    strategy: Literal["fixed", "timeout_race", "adaptive"] = "fixed"
    max_concurrent: int = Field(default=3, ge=1)
    timeout_sec: float = Field(default=5, gt=0)


# Запрос к одному API с общим для этой агрегации семафором
async def fetch_one(session, url, semaphore):
    async with semaphore:
        started = perf_counter()
        result = {"url": url}

        try:
            async with session.get(url) as response:
                result["status"] = response.status

                if 200 <= response.status < 300:
                    try:
                        result["data"] = await response.json()
                    except (aiohttp.ContentTypeError, ValueError):
                        result["data"] = await response.text(errors="replace")
                else:
                    result["error"] = response.reason or f"HTTP {response.status}"

        except asyncio.TimeoutError:
            result = {"url": url, "timeout": True}
        except aiohttp.ClientError as error:
            result = {"url": url, "error": str(error)}

        result["elapsed_ms"] = round((perf_counter() - started) * 1000, 1)
        return result

# Запрос к одному URL с адаптивным ограничением
async def fetch_adaptive(session, url, semaphore, state, ceiling):
    async with state.slot(ceiling):
        result = await fetch_one(session, url, semaphore)
        successful = 200 <= result.get("status", 0) < 300
        state.record(successful, result["elapsed_ms"], ceiling)
        return result


# Сбор ответов нескольких API по выбранной стратегии
@app.post("/aggregate")
async def aggregate(request: AggregateRequest):
    started = perf_counter()
    urls = [str(url) for url in request.urls]
    ceiling = request.max_concurrent

    if request.strategy == "timeout_race":
        limit = len(urls)
    else:
        limit = min(ceiling, len(urls))

    semaphore = asyncio.Semaphore(limit)
    timeout = aiohttp.ClientTimeout(
        total=request.timeout_sec,
        ceil_threshold=float("inf"),
    )

    states = {}
    if request.strategy == "adaptive":
        saved_states = app.state.adaptive_by_url
        for url in urls:
            if url not in saved_states:
                saved_states[url] = AdaptiveState(ceiling)
            states[url] = saved_states[url]

    async with aiohttp.ClientSession(timeout=timeout) as session:
        if request.strategy == "adaptive":
            tasks = (
                fetch_adaptive(session, url, semaphore, states[url], ceiling)
                for url in urls
            )
        else:
            tasks = (fetch_one(session, url, semaphore) for url in urls)

        results = await asyncio.gather(*tasks)

    successful = sum(200 <= result.get("status", 0) < 300 for result in results)
    response = {
        "request_id": str(uuid4()),
        "results": results,
        "summary": {
            "total": len(results),
            "successful": successful,
            "failed": len(results) - successful,
            "total_time_ms": round((perf_counter() - started) * 1000, 1),
            "strategy_used": request.strategy,
            "concurrent_used": limit,
        },
    }

    if request.strategy == "adaptive":
        response["adaptive_stats"] = {
            url: state.snapshot(ceiling) for url, state in states.items()
        }

    return response


if __name__ == "__main__":
    import sys

    if sys.argv[1:2] == ["test"]:
        from benchmark import run_cli

        run_cli(sys.argv[2:], aggregate, AggregateRequest, app.state.adaptive_by_url)
    else:
        import uvicorn

        uvicorn.run(app, host="127.0.0.1", port=8000)