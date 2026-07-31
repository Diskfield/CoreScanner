"""Tunable constants for CoreScanner. Edit freely while calibrating."""

# --- Window targeting ---
GAME_WINDOW_NAME = "Elite - Dangerous (CLIENT)"
WINDOW_REFRESH_INTERVAL_S = 5.0

# --- Capture loop ---
CAPTURE_HZ = 3.0
CAPTURE_INTERVAL_S = 1.0 / CAPTURE_HZ

# --- Detection: PWA glow (HSV) ---
GLOW_HSV_LOWER = (0, 120, 120)  # broad red->yellow-orange, just isolates "glowing"
GLOW_HSV_UPPER = (35, 255, 255)

MIN_GLOW_AREA_PX = 9000  # real glow blobs 13k-46k px; HUD chrome tops out ~9.2k
MIN_GLOW_SOLIDITY = 0.5  # real blobs 0.79-0.92; hollow HUD shapes down to 0.23
VIEWPORT_MAX_Y_FRACTION = 0.70  # bottom 30% is cockpit dashboard, never asteroids
MAX_GLOW_ASPECT_RATIO = 2.2  # real blobs ~1.0-1.2; UI bars/rows measured 8.5

# Top-band mask: contact badges/comms row/info bracket share glow color and,
# for badges, world-space anchored motion that mimics a real target.
HUD_EXCLUDE_REGIONS = [
    (0.0, 0.0, 1.0, 0.30),
]

# --- Detection: relative glow-intensity ranking ---
# Real fissure asteroids glow brightest relative to nearby decoys (source:
# steamcommunity.com sharedfiles 1593415736); color doesn't matter.
INTENSITY_TOP_PERCENTILE = 0.8  # flag top 20% by brightness
INTENSITY_MIN_ABSOLUTE = 5000  # floor when only 1 candidate; real solo hit scored 7461

# --- Detection: glow fill fraction ---
# Real rocks glow near-solid across their silhouette (measured 0.993);
# decoys only glow along crack lines, leaving gaps (measured 0.842, 0.696).
MIN_GLOW_FILL_FRACTION = 0.90

# --- Unused: shape-catalog classification (shape_catalog.py) ---
# Not wired into detect.py -- Hu-moment matching didn't separate good/bad
# on the small reference set. Kept for a future refinement layer.
CATALOG_HSV_LOWER = GLOW_HSV_LOWER
CATALOG_HSV_UPPER = GLOW_HSV_UPPER
CATALOG_MIN_BLOB_AREA_PX = 200
CATALOG_MIN_SOLIDITY = 0.75
SHAPE_MATCH_MAX_DISTANCE = 2.5
SHAPE_MATCH_MIN_MARGIN = 0.15

# --- Debug ---
DEBUG_DUMP = True  # dumps frames+masks to DEBUG_DUMP_DIR for tuning; disable for normal use
DEBUG_DUMP_DIR = "~/CoreScanner_debug"
DEBUG_DUMP_INTERVAL_S = 2.0

# --- Overlay ---
MARKER_COLOR = "yellow"
MARKER_FILL = "transparent"
MARKER_TTL_S = 2  # must outlive one missed cycle; refreshed each cycle
MARKER_ID_PREFIX = "corescanner"

HEARTBEAT_ID = "corescanner_heartbeat"
HEARTBEAT_COLOR = "yellow"
HEARTBEAT_SIZE = "normal"
HEARTBEAT_OFFSET_X = 20
HEARTBEAT_OFFSET_Y = 40
HEARTBEAT_TTL_S = 2  # must outlive one missed detection cycle; refreshed each cycle
