import cv2
import numpy as np
from dataclasses import dataclass


@dataclass
class FramePairTask:
    idx: int
    frame_a: np.ndarray
    frame_b: np.ndarray


def process_pair(task: FramePairTask, threshold: float, top_percent: float = 0.10):
    a = task.frame_a.astype(np.int16)
    b = task.frame_b.astype(np.int16)

    diff = a - b
    norm = np.sqrt(np.sum(diff.astype(np.float32) ** 2, axis=2))

    mask = norm > threshold
    out = task.frame_b.copy()

    if not mask.any():
        return task.idx, out

    significant = norm[mask]
    k = max(1, int(len(significant) * top_percent))
    threshold_top = np.partition(significant, -k)[-k]
    top_mask = mask & (norm >= threshold_top)

    top_u8 = top_mask.astype(np.uint8) * 255
    kernel = np.ones((3, 3), np.uint8)
    dilated = cv2.dilate(top_u8, kernel, iterations=1)
    border = (dilated > 0) & (top_u8 == 0)
    out[border] = (0, 0, 255)

    return task.idx, out


def process_pair_debug(task: FramePairTask, threshold: float,
                       top_percent: float = 0.10):

    a = task.frame_a.astype(np.int16)
    b = task.frame_b.astype(np.int16)

    diff = a - b
    norm = np.sqrt(np.sum(diff.astype(np.float32) ** 2, axis=2))  # (H, W)

    # ---- before ----
    before = task.frame_a.copy()

    # ---- significant: закрашиваем все пиксели выше порога T ----
    significant_vis = task.frame_b.copy()
    mask_all = norm > threshold

    if mask_all.any():
        # нормируем norm по значимым пикселям в диапазон [0..1]
        sig_values = norm[mask_all]
        vmin = float(sig_values.min())
        vmax = float(sig_values.max())
        rng = max(vmax - vmin, 1e-6)

        # карта интенсивности только там, где mask_all=True
        intensity = np.zeros_like(norm, dtype=np.float32)
        intensity[mask_all] = (norm[mask_all] - vmin) / rng   # 0..1

        # красный канал BGR = (0, 0, 255): закрашиваем прямо поверх кадра
        # со смешиванием в зависимости от интенсивности
        # фон остаётся исходным, поверх накладываем красный с alpha=intensity
        red_layer = np.zeros_like(significant_vis, dtype=np.float32)
        red_layer[..., 2] = 255.0                              # R = 255

        alpha = intensity[..., None]                            # (H, W, 1)
        base = significant_vis.astype(np.float32)
        blended = base * (1.0 - alpha) + red_layer * alpha
        significant_vis = np.clip(blended, 0, 255).astype(np.uint8)

    # ---- after: топ-10% обводим красной границей ----
    after = task.frame_b.copy()

    if mask_all.any():
        significant = norm[mask_all]
        k = max(1, int(len(significant) * top_percent))
        threshold_top = np.partition(significant, -k)[-k]
        top_mask = mask_all & (norm >= threshold_top)

        top_u8 = top_mask.astype(np.uint8) * 255
        kernel = np.ones((3, 3), np.uint8)
        dilated = cv2.dilate(top_u8, kernel, iterations=1)
        border = (dilated > 0) & (top_u8 == 0)
        after[border] = (0, 0, 255)

    return task.idx, before, significant_vis, after