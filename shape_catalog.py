"""Builds and caches a Hu-moment shape catalog from examples/good and examples/bad.

Not used by detect.py -- shape matching didn't separate good/bad on the
small reference set; kept for a possible future refinement layer. Drop new
screenshots into examples/good/ or examples/bad/, cache invalidates on mtime.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import cv2
import numpy as np

from cs_config import (
    CATALOG_HSV_LOWER,
    CATALOG_HSV_UPPER,
    CATALOG_MIN_BLOB_AREA_PX,
    CATALOG_MIN_SOLIDITY,
)

logger = logging.getLogger("CoreScanner.shape_catalog")

EXAMPLES_DIR = Path(__file__).resolve().parent / "examples"
CACHE_FILE = EXAMPLES_DIR / ".catalog_cache.json"


def _extract_blob_contours(image_bgr: np.ndarray) -> list[np.ndarray]:
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array(CATALOG_HSV_LOWER), np.array(CATALOG_HSV_UPPER))
    # close bridges gaps punched by the fissure grid texture; open removes stray specks
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    result = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < CATALOG_MIN_BLOB_AREA_PX:
            continue
        hull_area = cv2.contourArea(cv2.convexHull(c))
        solidity = area / hull_area if hull_area > 0 else 0
        if solidity < CATALOG_MIN_SOLIDITY:
            continue
        result.append(c)
    return result


def hu_moments(contour: np.ndarray) -> list[float]:
    moments = cv2.moments(contour)
    hu = cv2.HuMoments(moments).flatten()  # log-scale for comparable magnitudes, sign preserved
    return [(-1 if v < 0 else 1) * np.log10(abs(v) + 1e-30) for v in hu]


def _fingerprint_examples_dir() -> str:
    hasher = hashlib.sha1()
    for path in sorted(EXAMPLES_DIR.rglob("*.png")):
        stat = path.stat()
        hasher.update(f"{path.name}:{stat.st_mtime_ns}:{stat.st_size}".encode())
    return hasher.hexdigest()


def _build_catalog() -> list[dict]:
    entries: list[dict] = []
    for label in ("good", "bad"):
        label_dir = EXAMPLES_DIR / label
        if not label_dir.is_dir():
            continue
        for image_path in sorted(label_dir.glob("*.png")):
            image = cv2.imread(str(image_path))
            if image is None:
                logger.warning("Could not read catalog image %s", image_path)
                continue
            contours = _extract_blob_contours(image)
            for contour in contours:
                entries.append({
                    "label": label,
                    "source": image_path.name,
                    "hu": hu_moments(contour),
                })
    return entries


def load_catalog() -> list[dict]:
    fingerprint = _fingerprint_examples_dir()
    if CACHE_FILE.exists():
        try:
            cached = json.loads(CACHE_FILE.read_text())
            if cached.get("fingerprint") == fingerprint:
                return cached["entries"]
        except (json.JSONDecodeError, OSError, KeyError):
            pass

    entries = _build_catalog()
    try:
        CACHE_FILE.write_text(json.dumps({"fingerprint": fingerprint, "entries": entries}))
    except OSError:
        logger.warning("Could not write catalog cache to %s", CACHE_FILE)
    logger.info(
        "Shape catalog built: %d good, %d bad",
        sum(1 for e in entries if e["label"] == "good"),
        sum(1 for e in entries if e["label"] == "bad"),
    )
    return entries
