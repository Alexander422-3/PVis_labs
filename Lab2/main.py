import cv2
import time
from pathlib import Path
from gpu_processor import process_cuda, process_opencl
import pandas as pd


#ПАРСИНГ ИМЕНИ
import re

_NAME_RE = re.compile(r"^(?P<w>\d+)x(?P<h>\d+)_(?P<dur>\d+)(?P<unit>sec|min)\.mp4$", re.I)


def parse_name(name: str):
    m = _NAME_RE.match(name)
    if not m:
        return {"label": name, "res_label": "unknown", "dur_label": "unknown", "dur_sec": 0}
    w, h = int(m.group("w")), int(m.group("h"))
    dur, unit = int(m.group("dur")), m.group("unit").lower()
    dur_sec = dur * 60 if unit == "min" else dur
    return {
        "w": w, "h": h, "dur_sec": dur_sec,
        "res_label": f"{w}x{h}", "dur_label": f"{dur}{unit}",
        "label": f"{w}x{h}_{dur}{unit}",
    }


#ЗАГРУЗКА / СОХРАНЕНИЕ
def load_frames(video_path: Path):
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok: break
        frames.append(frame)
    cap.release()
    return frames, fps


def save_video(path: Path, frames, fps, size):
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for img in frames:
        vw.write(img)
    vw.release()


#ОБРАБОТКА ОДНОГО ВИДЕО
def process_video(video_path: Path, out_video_path: Path,
                  method: str = "cuda_2d", n: int = 4):
    frames, fps = load_frames(video_path)
    h, w = frames[0].shape[:2]

    print(f"  [INFO] Кадров: {len(frames)}, Разрешение: {w}x{h}")

    processed = []
    t0 = time.perf_counter()

    for i, frame in enumerate(frames):
        if method == "cuda_2d":
            res = process_cuda(frame, n, mode="2d_blocks")
        elif method == "cuda_1d":
            res = process_cuda(frame, n, mode="1d_blocks")
        elif method == "opencl_2d":
            res = process_opencl(frame, n, mode="2d")
        elif method == "opencl_1d":
            res = process_opencl(frame, n, mode="1d")
        else:
            res = frame

        processed.append(res)

        if (i + 1) % 100 == 0:
            print(f"  [INFO] Обработано {i + 1}/{len(frames)} кадров")

    elapsed = time.perf_counter() - t0
    save_video(out_video_path, processed, fps, (w, h))
    return elapsed, len(frames)


#ТРИПТИХИ
def save_debug_samples(video_path: Path, out_dir: Path, method: str = "cuda_2d", n: int = 4, samples: int = 5):
    out_dir.mkdir(parents=True, exist_ok=True)
    frames, _ = load_frames(video_path)
    total = len(frames)

    indices = [int(total * k / samples) for k in range(samples)]
    indices = [i for i in indices if i < total]

    for s, i in enumerate(indices):
        frame = frames[i]
        if method == "cuda_2d":
            res = process_cuda(frame, n, mode="2d_blocks")
        else:
            res = process_opencl(frame, n, mode="2d")

        prefix = f"sample_{s:02d}_frame{i:06d}"
        cv2.imwrite(str(out_dir / f"{prefix}_original.png"), frame)
        cv2.imwrite(str(out_dir / f"{prefix}_quantized.png"), res)

    print(f"  [INFO] Сохранено {len(indices)} сэмплов в {out_dir}")

#Statistic
def benchmark(videos, methods, repeats=3):
    print("\n=== РЕЖИМ 3: СБОР СТАТИСТИКИ ===")
    print(
        f"Планируется: {len(videos)} видео × {len(methods)} методов × {repeats} повторов = {len(videos) * len(methods) * repeats} замеров\n")

    rows = []
    out_dir = Path("out")

    for v in videos:
        meta = parse_name(v.name)
        print(f"Обработка файла: {v.name}")

        for method in methods:
            print(f"  Метод: {method} ...", end="", flush=True)

            for r in range(repeats):
                tmp_out = out_dir / "tmp_bench.mp4"
                elapsed, nframes = process_video(v, tmp_out, method=method)

                rows.append({
                    "video": v.name,
                    "label": meta["label"],
                    "resolution": meta["res_label"],
                    "duration_label": meta["dur_label"],
                    "method": method,
                    "repeat": r,
                    "time": elapsed
                })
                print(f" {elapsed:.2f}с", end="")
            print()

    df = pd.DataFrame(rows)
    df.to_csv("results.csv", index=False)
    print("\n[INFO] Результаты сохранены в results.csv")

    # Строим сводную таблицу (среднее время по каждому методу для каждого видео)
    summary = (df.groupby(["label", "method"])["time"]
               .agg(["mean", "std", "min", "max"])
               .reset_index())
    summary.to_csv("summary.csv", index=False)
    print("[INFO] Сводка сохранена в summary.csv")
    print("\nСтатистика собрана!")


#МЕНЮ
if __name__ == "__main__":
    Path("out").mkdir(exist_ok=True)
    Path("frames_debug").mkdir(exist_ok=True)

    videos = sorted(Path("videos").glob("*.mp4"))

    print("=" * 50)
    print("  Лабораторная работа №2: GPU (CUDA + OpenCL)")
    print("=" * 50)
    print(f"Найдено видео: {len(videos)}")
    for v in videos:
        print(f"  - {v.name}")
    print("\nВыберите режим:")
    print("  1 — Запись видео (CUDA 2D)")
    print("  2 — Триптихи (до/после) для отчёта")
    print("  3 — Сбор статистики")
    print("  0 — Выход")
    print("=" * 50)

    choice = input("Выбор: ").strip()

    if choice == "1":
        print("\n=== РЕЖИМ 1: ЗАПИСЬ ВИДЕО ===")
        for v in videos:
            print(f"\nОбработка: {v.name}")
            out_mp4 = Path("out") / f"{v.stem}_cuda_2d.mp4"
            elapsed, nframes = process_video(v, out_mp4, method="cuda_2d")
            print(f"  [DONE] Время: {elapsed:.2f}с | Файл: {out_mp4.name}")

    elif choice == "2":
        print("\n=== РЕЖИМ 2: ТРИПТИХИ ===")
        for v in videos:
            print(f"\nОбработка: {v.name}")
            debug_dir = Path("frames_debug") / v.stem
            # save_debug_samples(v, debug_dir, method="cuda_2d", samples=5)
            save_debug_samples(v, debug_dir, method="opencl_2d", samples=5)
    elif choice == "3":

        methods = ["cuda_2d", "cuda_1d", "opencl_2d", "opencl_1d"]

        benchmark(videos, methods, repeats=3)

    elif choice == "0":
        print("Выход.")
    else:
        print(f"Неизвестный выбор: {choice}")