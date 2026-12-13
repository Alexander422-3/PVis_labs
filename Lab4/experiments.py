import csv
from collections import Counter
from concurrent.futures import CancelledError
from datetime import datetime
from itertools import product

from simulation import build_distances, create_worker_pool, run_simulation


STRATEGIES = {
    "uniform": "Равномерная",
    "weighted": "С весами поворотов",
    "shortest": "По кратчайшему пути",
}
PROBABILITIES = (0.0, 0.01, 0.02, 0.05)
EPISODES_PER_START = 10
BASE_SEED = 42
MAX_STEPS = 500
CSV_FIELDS = (
    "scope", "strategy", "probability", "start_x", "start_y", "episodes",
    "deliveries", "crashes", "step_limit_reached", "success_rate", "mean_success_steps",
)


# Расчёт показателей по группе эпизодов
def summarize(strategy, probability, outcomes, start=None):
    counts = Counter(result for result, _ in outcomes)
    successful_steps = [steps for result, steps in outcomes if result == "доставка"]
    return {
        "scope": "all_starts" if start is None else "start",
        "strategy": strategy,
        "probability": probability,
        "start_x": "" if start is None else start[0],
        "start_y": "" if start is None else start[1],
        "episodes": len(outcomes),
        "deliveries": counts["доставка"],
        "crashes": counts["авария"],
        "step_limit_reached": counts["лимит шагов"],
        "success_rate": counts["доставка"] / len(outcomes),
        "mean_success_steps": (
            sum(successful_steps) / len(successful_steps) if successful_steps else None
        ),
    }


# Запись итогов в файлы для анализа и чтения
def write_results(output_dir, rows):
    output_dir.mkdir(parents=True, exist_ok=False)

    with (output_dir / "statistics.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "Статистика доставки груза",
        f"Эпизодов на сочетание стратегии, вероятности и старта: {EPISODES_PER_START}",
        f"Максимум шагов на эпизод: {MAX_STEPS}",
        f"Начальные значения генераторов: от {BASE_SEED} до {BASE_SEED + EPISODES_PER_START - 1}",
        "Вероятность выезда применяется к каждой свободной точке за один шаг.",
        "Доля успеха считается по всем эпизодам. Среднее число шагов — по доставкам.",
        "",
    ]
    for row in rows:
        if row["scope"] == "all_starts":
            scope = "Все старты"
        else:
            scope = f"Старт ({row['start_x']}, {row['start_y']})"
        mean = row["mean_success_steps"]
        mean_text = f"{mean:.2f}" if mean is not None else "нет успешных доставок"
        lines.append(
            f"{scope} | {STRATEGIES[row['strategy']]} | p={row['probability']:.2f} | "
            f"эпизодов {row['episodes']} | доставок {row['deliveries']} | "
            f"аварий {row['crashes']} | достигнут лимит {row['step_limit_reached']} | "
            f"успех {row['success_rate']:.1%} | среднее число шагов: {mean_text}"
        )

    (output_dir / "statistics.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


# Серия эпизодов на всех стартах с одинаковым набором начальных значений
def collect_statistics(grid, starts, destination, spawn_points, results_dir, progress, cancel):
    distances = build_distances(grid, destination)
    total = len(STRATEGIES) * len(PROBABILITIES) * len(starts) * EPISODES_PER_START
    completed = 0
    rows = []
    per_start_rows = []

    with create_worker_pool(grid, distances) as agent_pool, create_worker_pool(grid) as bot_pool:
        for strategy, probability in product(STRATEGIES, PROBABILITIES):
            all_outcomes = []
            for start in starts:
                outcomes = []
                for index in range(EPISODES_PER_START):
                    if cancel.is_set():
                        raise CancelledError()

                    outcome = run_simulation(
                        start, destination, spawn_points, strategy, agent_pool, bot_pool,
                        probability=probability, max_steps=MAX_STEPS, seed=BASE_SEED + index
                    )
                    outcomes.append(outcome)
                    completed += 1
                    progress.put((completed, total))

                per_start_rows.append(summarize(strategy, probability, outcomes, start))
                all_outcomes.extend(outcomes)

            rows.append(summarize(strategy, probability, all_outcomes))

    if cancel.is_set():
        raise CancelledError()

    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output_dir = results_dir / f"statistics_{stamp}"
    write_results(output_dir, rows + per_start_rows)
    return output_dir
