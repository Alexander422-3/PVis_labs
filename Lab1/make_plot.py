import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

# Папка для графиков
Path("figs_line").mkdir(exist_ok=True)

# Загружаем summary.csv
df = pd.read_csv("summary.csv")

# Три разрешения и три длительности
resolutions = ["960x408", "1280x544", "1920x816"]
durations   = ["30sec", "1min", "2min"]

# Для каждого разрешения — свой график
for res in resolutions:
    sub = df[df["resolution"] == res]

    plt.figure(figsize=(8, 5))

    for dur in durations:
        line = sub[sub["duration_label"] == dur].sort_values("workers")
        if line.empty:
            continue
        plt.plot(line["workers"], line["mean"],
                 marker="o", label=dur)

    plt.title(f"Среднее время от числа потоков — разрешение {res}")
    plt.xlabel("Число потоков (workers)")
    plt.ylabel("Среднее время, сек")
    plt.xticks([1, 4, 8])
    plt.grid(True, alpha=0.3)
    plt.legend(title="Длительность")
    plt.tight_layout()
    plt.savefig(f"figs_line/plot_{res}.png", dpi=150)
    plt.close()
    print(f"Сохранено: figs_line/plot_{res}.png")

print("\nГотово. Три графика в figs_line/")