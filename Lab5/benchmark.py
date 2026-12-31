import argparse
import asyncio
import csv
import json
from pathlib import Path

from aiohttp import web

from mock_apis import SCENARIOS, create_app


STRATEGIES = ("fixed", "timeout_race", "adaptive")
MAX_CONCURRENT = 3
TIMEOUT_SEC = 2.0
REQUESTS_PER_API = 3
SEED = 42

RESULT_FIELDS = (
    "scenario", "strategy", "repeat", "total_time_ms", "successful", "failed",
    "timeouts", "total", "concurrent_used",
)
ADAPTIVE_FIELDS = (
    "scenario", "repeat", "api", "url", "success_rate", "avg_ms",
    "adjusted_concurrency",
)


# Сохранение строк с явным порядком столбцов
def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


# Серия повторов для одной стратегии и одного сценария
async def run_series(scenario, strategy, repeats, aggregate, request_type, adaptive_states):
    adaptive_states.clear()
    runner = web.AppRunner(create_app(seed=SEED), handler_cancellation=True)
    await runner.setup()

    try:
        # Номер порта назначается автоматически. Вручную запускать эмуляторы не нужно.
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = runner.addresses[0][1]
        api_names = SCENARIOS[scenario]
        urls = [
            f"http://127.0.0.1:{port}/mock/{scenario}/{api}"
            for _ in range(REQUESTS_PER_API)
            for api in api_names
        ]
        request = request_type(
            urls=urls,
            strategy=strategy,
            max_concurrent=MAX_CONCURRENT,
            timeout_sec=TIMEOUT_SEC,
        )

        runs = []
        for repeat in range(1, repeats + 1):
            response = await aggregate(request)
            runs.append({
                "scenario": scenario.upper(),
                "strategy": strategy,
                "repeat": repeat,
                **response,
            })

        print(f"Сценарий {scenario.upper()}, {strategy}: {repeats} повторов готово.")
        return runs
    finally:
        await runner.cleanup()


# Подготовка данных для CSV и графиков
def summarize_runs(runs):
    results = []
    adaptive_history = []

    for run in runs:
        summary = run["summary"]
        results.append({
            "scenario": run["scenario"],
            "strategy": run["strategy"],
            "repeat": run["repeat"],
            "total_time_ms": summary["total_time_ms"],
            "successful": summary["successful"],
            "failed": summary["failed"],
            "timeouts": sum(result.get("timeout", False) for result in run["results"]),
            "total": summary["total"],
            "concurrent_used": summary["concurrent_used"],
        })

        for url, stats in run.get("adaptive_stats", {}).items():
            adaptive_history.append({
                "scenario": run["scenario"],
                "repeat": run["repeat"],
                "api": url.rsplit("/", 1)[-1],
                "url": url,
                **stats,
            })

    return results, adaptive_history


# Запуск всех сочетаний и сохранение результатов
async def run_benchmark(args, aggregate, request_type, adaptive_states):
    scenarios = tuple(SCENARIOS) if args.scenario == "all" else (args.scenario,)
    runs = []

    for scenario in scenarios:
        for strategy in STRATEGIES:
            runs.extend(await run_series(
                scenario, strategy, args.repeats, aggregate, request_type, adaptive_states
            ))

    results, adaptive_history = summarize_runs(runs)
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / "results.csv", results, RESULT_FIELDS)
    write_csv(args.output / "adaptive_history.csv", adaptive_history, ADAPTIVE_FIELDS)

    report = {
        "settings": {
            "scenarios": [scenario.upper() for scenario in scenarios],
            "strategies": STRATEGIES,
            "repeats": args.repeats,
            "max_concurrent": MAX_CONCURRENT,
            "timeout_sec": TIMEOUT_SEC,
            "requests_per_api": REQUESTS_PER_API,
            "seed": SEED,
        },
        "runs": runs,
    }
    (args.output / "results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Всего прогонов: {len(runs)}. Результаты: {args.output.resolve()}")


# Аргументы команды main.py test
def run_cli(argv, aggregate, request_type, adaptive_states):
    parser = argparse.ArgumentParser(prog="main.py test")
    parser.add_argument("--scenario", type=str.lower, choices=("all", *SCENARIOS), default="all")
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--output", type=Path, default=Path("report"))
    args = parser.parse_args(argv)
    if args.repeats < 1:
        parser.error("--repeats должен быть больше нуля")

    asyncio.run(run_benchmark(args, aggregate, request_type, adaptive_states))
