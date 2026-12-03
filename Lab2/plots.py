import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path

sns.set_theme(style="whitegrid")
Path("figs").mkdir(exist_ok=True)

df = pd.read_csv("results.csv")
summ = pd.read_csv("summary.csv")

# Чтобы на графиках длительности шли по порядку, а не по алфавиту
dur_order = ["15sec", "30sec", "60sec"]
df["duration_label"] = pd.Categorical(df["duration_label"], categories=dur_order, ordered=True)
summ["duration_label"] = summ["label"].apply(lambda x: x.split("_")[-1])
summ["duration_label"] = pd.Categorical(summ["duration_label"], categories=dur_order, ordered=True)

# ==========================================
# 1. Среднее время по методам (для каждого видео)
# ==========================================
plt.figure(figsize=(12, 6))
sns.barplot(data=df, x="method", y="time", hue="label", estimator="mean", errorbar=None)
plt.title("Среднее время обработки видео разными методами GPU")
plt.xlabel("Метод")
plt.ylabel("Среднее время, сек")
plt.xticks(rotation=15)
plt.tight_layout()
plt.savefig("figs/avg_time_methods.png", dpi=150)
plt.close()

# ==========================================
# 2. Зависимость времени от длительности видео (все методы)
# ==========================================
plt.figure(figsize=(10, 6))
sns.lineplot(data=df, x="duration_label", y="time", hue="method", marker="o", errorbar=None)
plt.title("Зависимость времени обработки от длительности видео")
plt.xlabel("Длительность видео")
plt.ylabel("Среднее время, сек")
plt.tight_layout()
plt.savefig("figs/time_vs_duration.png", dpi=150)
plt.close()

# ==========================================
# 3. ДИАГРАММА РАЗМАХА (Boxplot) по файлам
# ==========================================
plt.figure(figsize=(14, 6))
sns.boxplot(data=df, x="label", y="time", hue="method")
plt.title("Разброс времени выполнения (3 замера для каждой комбинации)")
plt.xlabel("Тестовый файл")
plt.ylabel("Время, сек")
plt.xticks(rotation=15)
plt.tight_layout()
plt.savefig("figs/boxplot_time.png", dpi=150)
plt.close()

# ==========================================
# 4. ДИАГРАММА РАЗМАХА (Boxplot) по методам
# ==========================================
plt.figure(figsize=(12, 6))
sns.boxplot(data=df, x="method", y="time", hue="label")
plt.title("Разброс времени по методам для всех видео")
plt.xlabel("Метод")
plt.ylabel("Время, сек")
plt.xticks(rotation=15)
plt.tight_layout()
plt.savefig("figs/boxplot_methods.png", dpi=150)
plt.close()

print("✅ Все графики сохранены в папку figs/")
print("  - avg_time_methods.png")
print("  - time_vs_duration.png")
print("  - boxplot_time.png")
print("  - boxplot_methods.png")