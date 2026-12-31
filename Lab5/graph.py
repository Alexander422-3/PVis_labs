import csv
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt


REPORT = Path(__file__).resolve().parent / "report"
SCENARIOS = {
    "A": "A — стабильный",
    "B": "B — медленный",
    "C": "C — нестабильный",
}
API_LABELS = {
    "api-1": "Погода (api-1)",
    "api-2": "Транспорт (api-2)",
    "api-3": "Афиша (api-3)",
}

STRATEGIES = ("fixed", "timeout_race", "adaptive")
COLORS = ("#416994", "#078373", "#8252A3")


def read_csv(filename):
    with (REPORT / filename).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def save_graph(fig, filename):
    fig.savefig(REPORT / filename, dpi=300, facecolor="white")
    plt.close(fig)


# Среднее время выполнения по сценариям и стратегиям
def plot_mean_time(groups):
    fig, ax = plt.subplots(figsize=(10, 5), layout="constrained")
    positions = range(len(SCENARIOS))

    for i, (strategy, color) in enumerate(zip(STRATEGIES, COLORS)):
        times = [
            mean(float(row["total_time_ms"]) for row in groups[scenario, strategy]) / 1000
            for scenario in SCENARIOS
        ]
        x = [position + (i - 1) * 0.25 for position in positions]
        bars = ax.bar(x, times, width=0.23, color=color, label=strategy)
        ax.bar_label(
            bars, labels=[f"{t:.2f}".replace(".", ",") for t in times], padding=3
        )

    ax.set_xticks(positions, list(SCENARIOS.values()))
    ax.set_title("Среднее время агрегации")
    ax.set_ylabel("Среднее время, с")
    ax.set_ylim(bottom=0)
    ax.margins(y=0.12)
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    save_graph(fig, "lab5_mean_time.png")


# Изменение лимита каждого API после очередного прогона
def plot_adaptive_limits(history):
    fig, ax = plt.subplots(figsize=(10, 5), layout="constrained")
    scenario_c = [row for row in history if row["scenario"] == "C"]
    styles = {
        "api-1": ("#078373", "-", "o"),
        "api-2": ("#2B61AC", "--", "s"),
        "api-3": ("#AD5B13", ":", "D"),
    }

    for api, (color, line, marker) in styles.items():
        rows = sorted(
            (row for row in scenario_c if row["api"] == api),
            key=lambda row: int(row["repeat"]),
        )
        repeats = [int(row["repeat"]) for row in rows]
        limits = [int(row["adjusted_concurrency"]) for row in rows]
        ax.step(
            repeats, limits, where="post", label=API_LABELS[api], color=color,
            linestyle=line, marker=marker, linewidth=2.5, markerfacecolor="white",
        )

    ax.set_title("Изменение лимитов adaptive в сценарии C")
    ax.set_xlabel("Номер прогона")
    ax.set_ylabel("Лимит одновременных запросов")
    ax.set_xticks(sorted({int(row["repeat"]) for row in scenario_c}))
    ax.set_yticks(sorted({int(row["adjusted_concurrency"]) for row in scenario_c}))
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    save_graph(fig, "lab5_adaptive_limits.png")


# Сравнение числа успешных ответов, HTTP-ошибок и таймаутов
def plot_request_outcomes(groups):
    fig, axes = plt.subplots(1, 3, figsize=(12, 5), sharey=True, layout="constrained")
    fig.suptitle("Успешные и неуспешные запросы")

    for ax, (scenario, title) in zip(axes, SCENARIOS.items()):
        success = [
            sum(int(row["successful"]) for row in groups[scenario, s])
            for s in STRATEGIES
        ]
        timeouts = [
            sum(int(row["timeouts"]) for row in groups[scenario, s])
            for s in STRATEGIES
        ]
        failed = [
            sum(int(row["failed"]) for row in groups[scenario, s])
            for s in STRATEGIES
        ]
        errors = [count - timeout for count, timeout in zip(failed, timeouts)]

        bottom = [0] * len(STRATEGIES)
        for values, label, color in (
            (success, "Успешные", "#11816C"),
            (errors, "HTTP-ошибки", "#BC4D40"),
            (timeouts, "Таймауты", "#E0A64A"),
        ):
            bars = ax.bar(STRATEGIES, values, bottom=bottom, color=color, label=label)
            ax.bar_label(
                bars, labels=[str(v) if v else "" for v in values],
                label_type="center", color="white", weight="bold",
            )
            bottom = [old + value for old, value in zip(bottom, values)]

        ax.set_title(title)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=0.25)

    axes[0].set_ylabel("Число запросов")
    axes[-1].legend(loc="upper left", bbox_to_anchor=(1, 1))
    save_graph(fig, "lab5_request_outcomes.png")


def main():
    results = read_csv("results.csv")
    history = read_csv("adaptive_history.csv")
    groups = {
        (scenario, strategy): [
            row for row in results
            if row["scenario"] == scenario and row["strategy"] == strategy
        ]
        for scenario in SCENARIOS
        for strategy in STRATEGIES
    }

    if any(not rows for rows in groups.values()):
        raise SystemExit("Для графиков нужны результаты всех трёх сценариев и стратегий.")

    plot_mean_time(groups)
    plot_adaptive_limits(history)
    plot_request_outcomes(groups)
    print(f"Три графика сохранены в {REPORT}")


if __name__ == "__main__":
    main()
