"""Finds glow candidates and flags the most intensely-glowing ones (see cs_config.py for calibration notes)."""
from __future__ import annotations

import cv2
import numpy as np

from cs_config import (
    GLOW_HSV_LOWER,
    GLOW_HSV_UPPER,
    HUD_EXCLUDE_REGIONS,
    INTENSITY_MIN_ABSOLUTE,
    INTENSITY_TOP_PERCENTILE,
    MAX_GLOW_ASPECT_RATIO,
    MIN_GLOW_AREA_PX,
    MIN_GLOW_FILL_FRACTION,
    MIN_GLOW_SOLIDITY,
    VIEWPORT_MAX_Y_FRACTION,
)


def _blob_mask(shape_hw: tuple[int, int], contour: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    x, y, w, h = box
    mask = np.zeros(shape_hw, dtype=np.uint8)
    cv2.drawContours(mask, [contour], -1, 255, thickness=cv2.FILLED, offset=(-x, -y))
    return mask


def _brightness_score(hsv: np.ndarray, contour: np.ndarray, box: tuple[int, int, int, int]) -> float:
    """Mean S*V inside the contour's mask -- rewards glow that's both bright and saturated."""
    x, y, w, h = box
    blob_mask = _blob_mask((h, w), contour, box)
    roi = hsv[y:y + h, x:x + w]
    sat = roi[:, :, 1].astype(np.float32)
    val = roi[:, :, 2].astype(np.float32)
    weighted = sat * val
    return float(weighted[blob_mask > 0].mean()) if np.any(blob_mask) else 0.0


def _fill_fraction(glow_mask: np.ndarray, contour: np.ndarray, box: tuple[int, int, int, int]) -> float:
    """Fraction of the blob's filled silhouette that's glow-colored in the raw mask."""
    x, y, w, h = box
    blob_mask = _blob_mask((h, w), contour, box)
    raw_roi = glow_mask[y:y + h, x:x + w]
    filled = int(np.count_nonzero(blob_mask))
    if filled == 0:
        return 0.0
    lit = int(np.count_nonzero(cv2.bitwise_and(raw_roi, blob_mask)))
    return lit / filled


def find_crackable_targets(
    frame_bgr: np.ndarray,
    debug: dict | None = None,
) -> list[tuple[int, int, int, int]]:
    """Return confirmed target boxes as (x, y, w, h) in frame-local coords.

    If `debug` is passed, it's filled in-place with intermediate arrays
    ("glow_mask", "closed_mask") for inspection/tuning.
    """
    frame_h, frame_w = frame_bgr.shape[:2]

    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    glow_mask = cv2.inRange(hsv, np.array(GLOW_HSV_LOWER), np.array(GLOW_HSV_UPPER))
    for fx, fy, fw, fh in HUD_EXCLUDE_REGIONS:
        x0, y0 = int(fx * frame_w), int(fy * frame_h)
        x1, y1 = int((fx + fw) * frame_w), int((fy + fh) * frame_h)
        glow_mask[y0:y1, x0:x1] = 0
    closed_mask = cv2.morphologyEx(glow_mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    closed_mask = cv2.morphologyEx(closed_mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    glow_contours, _ = cv2.findContours(closed_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    viewport_max_y = VIEWPORT_MAX_Y_FRACTION * frame_h

    candidates: list[tuple[tuple[int, int, int, int], float]] = []
    for contour in glow_contours:
        area = cv2.contourArea(contour)
        if area < MIN_GLOW_AREA_PX:
            continue
        box = cv2.boundingRect(contour)
        x, y, w, h = box
        if y > viewport_max_y:
            continue
        aspect = max(w / h, h / w) if w > 0 and h > 0 else float("inf")
        if aspect > MAX_GLOW_ASPECT_RATIO:
            continue
        hull_area = cv2.contourArea(cv2.convexHull(contour))
        solidity = area / hull_area if hull_area > 0 else 0.0
        if solidity < MIN_GLOW_SOLIDITY:
            continue
        fill_fraction = _fill_fraction(glow_mask, contour, box)
        if fill_fraction < MIN_GLOW_FILL_FRACTION:
            continue
        score = _brightness_score(hsv, contour, box)
        candidates.append((box, score))

    if not candidates:
        boxes: list[tuple[int, int, int, int]] = []
    elif len(candidates) == 1:
        box, score = candidates[0]
        boxes = [box] if score >= INTENSITY_MIN_ABSOLUTE else []
    else:
        scores = sorted(score for _, score in candidates)
        cutoff_index = min(int(len(scores) * INTENSITY_TOP_PERCENTILE), len(scores) - 1)
        cutoff = scores[cutoff_index]
        boxes = [box for box, score in candidates if score >= cutoff]

    if debug is not None:
        debug["glow_mask"] = glow_mask
        debug["closed_mask"] = closed_mask
        debug["candidate_count"] = len(candidates)
        debug["flagged_count"] = len(boxes)

    return boxes
