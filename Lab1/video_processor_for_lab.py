import cv2
import numpy as np
from dataclasses import dataclass


@dataclass
class FramePairTask:
    idx: int
    frame_a: np.ndarray
    frame_b: np.ndarray


def _analyze_pair(task: FramePairTask, threshold: float, top_fraction: float = 0.10):
    a = task.frame_a.astype(np.int16)
    b = task.frame_b.astype(np.int16)

    diff = a - b
    norm = np.sqrt(np.sum(diff.astype(np.float32) ** 2, axis=2))  # (H, W)

    before = task.frame_a.copy()
    after = task.frame_b.copy()

    mask = norm > threshold
    if not mask.any():
        # нет значимых изменений — significant = чистый чёрный кадр
        significant_vis = np.zeros_like(task.frame_b)
        return before, significant_vis, after

    #significant_vis: тепловая карта всех значимых изменений
    sig_values = norm[mask]
    vmin = float(sig_values.min())
    vmax = float(sig_values.max())
    rng = max(vmax - vmin, 1e-6)

    intensity = np.zeros_like(norm, dtype=np.float32)
    intensity[mask] = (norm[mask] - vmin) / rng  # 0..1

    red_layer = np.zeros_like(task.frame_b, dtype=np.float32)
    red_layer[..., 2] = 255.0  # R = 255

    alpha = intensity[..., None]
    base = task.frame_b.astype(np.float32)
    significant_vis = np.clip(base * (1.0 - alpha) + red_layer * alpha, 0, 255).astype(np.uint8)

    #after: топ-10% обводим красной границе
    k = max(1, int(len(sig_values) * top_fraction))
    threshold_top = np.partition(sig_values, -k)[-k]
    top_mask = mask & (norm >= threshold_top)

    top_u8 = top_mask.astype(np.uint8) * 255
    kernel = np.ones((3, 3), np.uint8)
    dilated = cv2.dilate(top_u8, kernel, iterations=1)
    border = (dilated > 0) & (top_u8 == 0)
    after[border] = (0, 0, 255)

    return before, significant_vis, after


def process_pair(task: FramePairTask, threshold: float, top_fraction: float = 0.10):
    _, _, after = _analyze_pair(task, threshold, top_fraction)
    return task.idx, after


def process_pair_debug(task: FramePairTask, threshold: float, top_fraction: float = 0.10):
    before, significant_vis, after = _analyze_pair(task, threshold, top_fraction)
    return task.idx, before, significant_vis, after