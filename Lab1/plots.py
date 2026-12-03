import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path

sns.set_theme(style="whitegrid")
Path("figs").mkdir(exist_ok=True)

df = pd.read_csv("results.csv")
summ = pd.read_csv("summary.csv")

# Порядок по возрастанию разрешения и длительности
res_order = ["960x408", "1280x544", "1920x816"]
dur_order = ["30sec", "1min", "2min"]
df["resolution"] = pd.Categorical(df["resolution"], res_order, ordered=True)
df["duration_label"] = pd.Categorical(df["duration_label"], dur_order, ordered=True)
summ["resolution"] = pd.Categorical(summ["resolution"], res_order, ordered=True)
summ["duration_label"] = pd.Categorical(summ["duration_label"], dur_order, ordered=True)


# --- 1. Среднее время vs число воркеров, отдельный график на каждый файл ---
for label in sorted(summ["label"].unique()):
    sub = summ[summ["label"] == label]
    plt.figure(figsize=(9, 5))
    for mode, marker in [("thread", "o"), ("process", "s")]:
        s = sub[sub["mode"] == mode].sort_values("workers")
        plt.plot(s["workers"], s["mean"], marker=marker, label=mode)
    plt.title(f"Среднее время от числа воркеров — {label}")
    plt.xlabel("Число потоков/процессов")
    plt.ylabel("Время, с")
    plt.legend()
    plt.tight_layout()
    plt.savefig(f"figs/avg_{label}.png", dpi=150)
    plt.close()


# --- 2. Общая панель по всем файлам ---
g = sns.FacetGrid(summ, col="label", hue="mode",
                  col_wrap=3, sharey=False, height=4)
g.map(sns.lineplot, "workers", "mean", marker="o")
g.add_legend()
g.savefig("figs/avg_all.png", dpi=150)
plt.close("all")


# --- 3. Зависимость от РАЗРЕШЕНИЯ (для фиксированной длительности) ---
for dur in dur_order:
    sub = summ[summ["duration_label"] == dur]
    if sub.empty:
        continue
    plt.figure(figsize=(9, 5))
    sns.lineplot(data=sub, x="workers", y="mean",
                 hue="resolution", style="mode", markers=True)
    plt.title(f"Среднее время от числа воркеров — длительность {dur}")
    plt.xlabel("Число потоков/процессов")
    plt.ylabel("Время, с")
    plt.tight_layout()
    plt.savefig(f"figs/by_res_{dur}.png", dpi=150)
    plt.close()


# --- 4. Зависимость от ДЛИТЕЛЬНОСТИ (для фиксированного разрешения) ---
for res in res_order:
    sub = summ[summ["resolution"] == res]
    if sub.empty:
        continue
    plt.figure(figsize=(9, 5))
    sns.lineplot(data=sub, x="workers", y="mean",
                 hue="duration_label", style="mode", markers=True)
    plt.title(f"Среднее время от числа воркеров — разрешение {res}")
    plt.xlabel("Число потоков/процессов")
    plt.ylabel("Время, с")
    plt.tight_layout()
    plt.savefig(f"figs/by_dur_{res}.png", dpi=150)
    plt.close()


# --- 5. Boxplot: разброс по всем файлам ---
plt.figure(figsize=(14, 6))
sns.boxplot(data=df, x="label", y="time", hue="mode")
plt.title("Диаграмма размаха времени исполнения (все файлы)")
plt.xticks(rotation=30, ha="right")
plt.tight_layout()
plt.savefig("figs/boxplot_all.png", dpi=150)
plt.close()


# --- 6. Boxplot: разброс по длительностям (все разрешения, workers=max) ---
wmax = int(df["workers"].max())
plt.figure(figsize=(11, 6))
sns.boxplot(data=df[df["workers"] == wmax],
            x="duration_label", y="time",
            hue="resolution", order=dur_order)
plt.title(f"Разброс времени по длительностям при workers={wmax}")
plt.xlabel("Длительность фрагмента")
plt.ylabel("Время, с")
plt.tight_layout()
plt.savefig("figs/boxplot_duration.png", dpi=150)
plt.close()


# --- 7. Boxplot: разброс по разрешениям ---
plt.figure(figsize=(11, 6))
sns.boxplot(data=df[df["workers"] == wmax],
            x="resolution", y="time",
            hue="duration_label", order=res_order)
plt.title(f"Разброс времени по разрешениям при workers={wmax}")
plt.xlabel("Разрешение")
plt.ylabel("Время, с")
plt.tight_layout()
plt.savefig("figs/boxplot_resolution.png", dpi=150)
plt.close()


# --- 8. Тепловая карта: среднее время по (разрешение × длительность) ---
pivot = (summ[summ["mode"] == "process"]
         .pivot_table(index="resolution", columns="duration_label",
                      values="mean", aggfunc="mean"))
plt.figure(figsize=(8, 5))
sns.heatmap(pivot, annot=True, fmt=".1f", cmap="YlOrRd")
plt.title("Среднее время (сек), режим process, workers=max")
plt.tight_layout()
plt.savefig("figs/heatmap.png", dpi=150)
plt.close()

print("Графики сохранены в figs/")