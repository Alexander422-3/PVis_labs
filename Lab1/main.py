import re
import cv2
import time
import psutil
import platform
import socket
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from video_processor import FramePairTask, process_pair, process_pair_debug
from typing import Optional
import pandas as pd
import numpy as np


# ---------- парсинг имени: 1920x816_30sec.mp4 ----------

_NAME_RE = re.compile(r"^(?P<w>\d+)x(?P<h>\d+)_(?P<dur>\d+)(?P<unit>sec|min)\.mp4$", re.I)


def parse_name(name: str):
    """
    Возвращает dict с ключами: w, h, dur_sec, res_label, dur_label, label
    Пример: '1920x816_2min.mp4' -> w=1920, h=816, dur_sec=120,
            res_label='1920x816', dur_label='2min', label='1920x816_2min'
    """
    m = _NAME_RE.match(name)
    if not m:
        raise ValueError(f"Не могу распарсить имя: {name}")
    w = int(m.group("w"))
    h = int(m.group("h"))
    dur = int(m.group("dur"))
    unit = m.group("unit").lower()
    dur_sec = dur * 60 if unit == "min" else dur
    return {
        "w": w, "h": h,
        "dur_sec": dur_sec,
        "res_label": f"{w}x{h}",
        "dur_label": f"{dur}{unit}",
        "label": f"{w}x{h}_{dur}{unit}",
    }


# ---------- загрузка / сохранение ----------

def load_frames(video_path: Path):
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()
    return frames, fps, (w, h)


def save_video(path: Path, frames, fps, size):
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for img in frames:
        vw.write(img)
    vw.release()


def save_frames_png(folder: Path, frames, every: int = 1):
    folder.mkdir(parents=True, exist_ok=True)
    for i, img in enumerate(frames):
        if i % every != 0:
            continue
        cv2.imwrite(str(folder / f"frame_{i:06d}.png"), img)


# ---------- обработка одного видео ----------

def process_video(video_path: Path,
                  out_video_path: Path,
                  out_frames_dir: Optional[Path] = None,
                  save_every: int = 1,
                  n: int = 2,
                  threshold: float = 60.0,
                  workers: int = 4,
                  mode: str = "process"):
    frames, fps, size = load_frames(video_path)
    if len(frames) < n + 1:
        raise ValueError(f"{video_path}: слишком короткое для n={n}")

    tasks = [FramePairTask(i, frames[i], frames[i + n])
             for i in range(len(frames) - n)]

    Executor = ThreadPoolExecutor if mode == "thread" else ProcessPoolExecutor

    t0 = time.perf_counter()
    with Executor(max_workers=workers) as ex:
        futures = [ex.submit(process_pair, t, threshold) for t in tasks]
        results = [f.result() for f in futures]
    elapsed = time.perf_counter() - t0

    results.sort(key=lambda x: x[0])
    ordered = [img for _, img in results]
    tail = frames[len(frames) - n:]
    full = ordered + tail

    save_video(out_video_path, full, fps, size)
    if out_frames_dir is not None:
        save_frames_png(out_frames_dir, full, every=save_every)

    return elapsed, len(frames)


# ---------- инфо о железе ----------

def hw_info():
    vm = psutil.virtual_memory()
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "host": socket.gethostname(),
        "cpu": platform.processor() or platform.machine(),
        "cpu_physical": psutil.cpu_count(logical=False),
        "cpu_logical": psutil.cpu_count(logical=True),
        "ram_gb": round(vm.total / 1e9, 2),
        "python": platform.python_version(),
        "opencv": cv2.__version__,
        "numpy": np.__version__,
    }


# ---------- бенчмарк ----------

def benchmark(videos, n, threshold, workers_list, repeats=5,
              out_dir=Path("out")):
    out_dir.mkdir(exist_ok=True)
    tmp_out = out_dir / "tmp_bench.mp4"
    rows = []

    for video in videos:
        meta = parse_name(video.name)
        for workers in workers_list:
            for mode in ("thread",):
                # прогрев
                try:
                    process_video(video, tmp_out,
                                  n=n, threshold=threshold,
                                  workers=workers, mode=mode)
                except Exception as e:
                    print(f"skip {video.name} {mode} {workers}: {e}")
                    continue

                for r in range(repeats):
                    try:
                        t, nf = process_video(video, tmp_out,
                                              n=n, threshold=threshold,
                                              workers=workers, mode=mode)
                        rows.append({
                            "video": video.name,
                            "label": meta["label"],
                            "resolution": meta["res_label"],
                            "duration_s": meta["dur_sec"],
                            "duration_label": meta["dur_label"],
                            "frames": nf,
                            "workers": workers,
                            "mode": mode,
                            "repeat": r,
                            "time": t,
                        })
                        print(f"{video.name} | {mode:7s} | w={workers} | "
                              f"rep={r} | {t:.3f}s")
                    except Exception as e:
                        print(f"err {video.name} {mode} {workers}: {e}")
    return pd.DataFrame(rows)




def save_debug_samples(video_path: Path, out_dir: Path,
                       n: int, threshold: float,
                       samples: int = 5,
                       workers: int = 4, mode: str = "process"):
    out_dir.mkdir(parents=True, exist_ok=True)

    frames, fps, size = load_frames(video_path)
    total = len(frames)
    if total < n + 1:
        print(f"[skip] {video_path}: слишком короткое")
        return

    max_i = total - n - 1

    if max_i < samples:
        indices = list(range(max_i + 1))
    else:
        step = max_i / (samples - 1) if samples > 1 else 0
        indices = [int(round(step * k)) for k in range(samples)]

    for s, i in enumerate(indices):
        task = FramePairTask(i, frames[i], frames[i + n])

        # для отладки — простой вызов в главном процессе, без пула
        _, before, significant_vis, after = process_pair_debug(
            task, threshold
        )

        prefix = f"sample_{s:02d}_frame{i:06d}"
        cv2.imwrite(str(out_dir / f"{prefix}_before.png"),      before)
        cv2.imwrite(str(out_dir / f"{prefix}_significant.png"), significant_vis)
        cv2.imwrite(str(out_dir / f"{prefix}_after.png"),       after)

    print(f"[DEBUG] {video_path.name}: сохранено {len(indices)} сэмплов "
          f"→ {out_dir}")




if __name__ == "__main__":
    N = 2                    # шаг сравнения кадров (1..6)
    THRESHOLD = 60.0         # порог T
    DEMO_WORKERS = 8         # число потоков для записи видео

    # параметры для бенчмарка
    BENCH_WORKERS = [1, 4, 8]
    BENCH_REPEATS = 5
    BENCH_MODE = "thread"

    DEBUG_SAMPLES = 5        # сэмплов на видео

    Path("out").mkdir(exist_ok=True)
    Path("frames_debug").mkdir(exist_ok=True)

    # ---------- инфо о железе ----------
    info = hw_info()
    with open("hw_info.txt", "w", encoding="utf-8") as f:
        for k, v in info.items():
            f.write(f"{k}: {v}\n")

    videos = sorted(Path("videos").glob("*.mp4"))

    # ---------- МЕНЮ ----------
    print("=" * 64)
    print("  Лабораторная работа №1 — вариант 5")
    print("=" * 64)
    print("  Аппаратная база:")
    for k, v in info.items():
        print(f"    {k:14s}: {v}")
    print(f"\n  Найдено видео: {len(videos)}")
    for v in videos:
        print(f"    {v.name}  ->  {parse_name(v.name)['label']}")
    print()
    print("  Выберите режим:")
    print("    1 — запись 9 видео с красным контуром      → out/")
    print("    2 — покадровая визуализация (триптихи)     → frames_debug/")
    print("    3 — сбор статистики (thread, [1,4,8], ×5)  → results.csv, summary.csv")
    print("    0 — выход")
    print("=" * 64)

    choice = input("  Введите 1 / 2 / 3 / 0: ").strip()

    # РЕЖИМ 1: запись 9 видео с красным контуром
    if choice == "1":
        print(f"\n=== РЕЖИМ 1: запись видео ===\n")

        for v in videos:
            out_mp4 = Path("out") / f"{v.stem}_demo.mp4"
            t, nf = process_video(
                v, out_mp4,
                out_frames_dir=None,
                n=N, threshold=THRESHOLD,
                workers=DEMO_WORKERS,
                mode="process",
            )
            print(f"[DEMO] {v.name:25s} | кадров={nf} | {t:.2f}с")

        print("\nРЕЖИМ 1 готов:")
        print(f"  mp4 → out/")
    # РЕЖИМ 2: покадровая визуализация (триптихи)
    elif choice == "2":
        print(f"\n=== РЕЖИМ 2: покадровая визуализация ===\n")
        print(f"Сэмплов на видео: {DEBUG_SAMPLES}")
        print(f"Папка: frames_debug/\n")

        debug_root = Path("frames_debug")
        for v in videos:
            save_debug_samples(
                video_path=v,
                out_dir=debug_root / v.stem,
                n=N, threshold=THRESHOLD,
                samples=DEBUG_SAMPLES,
            )

        print("\nРЕЖИМ 2 готов:")
        print(f"  PNG триптихи → frames_debug/")
    # РЕЖИМ 3: статистика=
    elif choice == "3":
        print(f"\n=== РЕЖИМ 3: BENCH ===\n")
        print(f"Файлов: {len(videos)}")
        print(f"Workers: {BENCH_WORKERS}")
        print(f"Режим: {BENCH_MODE}")
        print(f"Повторов: {BENCH_REPEATS}\n")

        df = benchmark(videos, N, THRESHOLD, BENCH_WORKERS,
                       repeats=BENCH_REPEATS)
        df.to_csv("results.csv", index=False)

        summary = (df.groupby(
                       ["label", "resolution", "duration_label",
                        "mode", "workers"])["time"]
                     .agg(["mean", "std", "min", "max"])
                     .reset_index())
        summary.to_csv("summary.csv", index=False)

        print("\n=== Сводка ===")
        print(summary.to_string(index=False))
        print("\nРЕЖИМ 3 готов:")
        print(f"  results.csv")
        print(f"  summary.csv")
    # ВЫХОД
    elif choice == "0":
        print("Выход.")

    else:
        print(f"Неизвестный выбор: {choice!r}. Запусти снова.")



