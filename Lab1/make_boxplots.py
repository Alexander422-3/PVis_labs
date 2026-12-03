# """
# Строит 2 boxplot'а:
#   1. По 9 файлам — разброс времени.
#   2. По 3 длительностям (с группировкой по разрешениям).
# """
# import pandas as pd
# import matplotlib.pyplot as plt
# import seaborn as sns
# from pathlib import Path
#
# sns.set_theme(style="whitegrid")
# Path("figs_box").mkdir(exist_ok=True)
#
# df = pd.read_csv("results.csv")
#
# # Порядок по возрастанию
# res_order = ["960x408", "1280x544", "1920x816"]
# dur_order = ["30sec", "1min", "2min"]
#
# df["resolution"] = pd.Categorical(df["resolution"], res_order, ordered=True)
# df["duration_label"] = pd.Categorical(df["duration_label"], dur_order, ordered=True)
#
#
# # ---------- Boxplot 1: по 9 файлам ----------
# plt.figure(figsize=(14, 6))
# sns.boxplot(data=df, x="label", y="time")
# plt.title("Разброс времени по 9 тестовым файлам")
# plt.xticks(rotation=30, ha="right")
# plt.xlabel("Файл")
# plt.ylabel("Время, сек")
# plt.tight_layout()
# plt.savefig("figs_box/boxplot_by_file.png", dpi=150)
# plt.close()
# print("Сохранено: figs_box/boxplot_by_file.png")
#
#
# # ---------- Boxplot 2: по длительностям ----------
# plt.figure(figsize=(11, 6))
# sns.boxplot(data=df, x="duration_label", y="time",
#             hue="resolution", order=dur_order)
# plt.title("Разброс времени по длительностям (по разрешениям)")
# plt.xlabel("Длительность фрагмента")
# plt.ylabel("Время, сек")
# plt.tight_layout()
# plt.savefig("figs_box/boxplot_by_duration.png", dpi=150)
# plt.close()
# print("Сохранено: figs_box/boxplot_by_duration.png")
#
# print("\nГотово. Два boxplot'а в figs_box/")

# """
# Строит 3 boxplot'а — по одному на длительность (30sec, 1min, 2min).
# В каждой диаграмме — 9 значений (3 разрешения × 3 workers).
# """
# import pandas as pd
# import matplotlib.pyplot as plt
# import seaborn as sns
# from pathlib import Path
#
# sns.set_theme(style="whitegrid")
# Path("figs_box").mkdir(exist_ok=True)
#
# df = pd.read_csv("results.csv")
#
# # Для каждой длительности — свой boxplot
# for dur in ["30sec", "1min", "2min"]:
#     sub = df[df["duration_label"] == dur]
#
#     plt.figure(figsize=(8, 6))
#     sns.boxplot(y=sub["time"], color="steelblue")
#     plt.title(f"Разброс времени для фрагментов длительностью {dur}")
#     plt.ylabel("Время, сек")
#     plt.xlabel(dur)
#     plt.tight_layout()
#     plt.savefig(f"figs_box/boxplot_{dur}.png", dpi=150)
#     plt.close()
#     print(f"Сохранено: figs_box/boxplot_{dur}.png")
#
# print("\nГотово. 3 boxplot'а в figs_box/")


"""
Строит 3 boxplot'а — по одному на длительность.
В каждом — 3 ящика: 960x408, 1280x544, 1920x816.
"""
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path

sns.set_theme(style="whitegrid")
Path("figs_box").mkdir(exist_ok=True)

df = pd.read_csv("results.csv")

# Порядок разрешений
res_order = ["960x408", "1280x544", "1920x816"]
df["resolution"] = pd.Categorical(df["resolution"], res_order, ordered=True)

for dur in ["30sec", "1min", "2min"]:
    sub = df[df["duration_label"] == dur]

    plt.figure(figsize=(9, 6))
    sns.boxplot(data=sub, x="resolution", y="time",
                order=res_order)
    plt.title(f"Разброс времени для фрагментов длительностью {dur}")
    plt.xlabel("Разрешение")
    plt.ylabel("Время, сек")
    plt.tight_layout()
    plt.savefig(f"figs_box/boxplot_res_{dur}.png", dpi=150)
    plt.close()
    print(f"Сохранено: figs_box/boxplot_res_{dur}.png")

print("\nГотово. 3 boxplot'а в figs_box/")