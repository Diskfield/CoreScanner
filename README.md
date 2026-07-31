# CoreScanner

EDMC plugin that visually detects crackable deep-core ("fissure") asteroids in Elite Dangerous, before you fire a Prospector Limpet.

Journal events only report crackable status *after* a limpet hits. CoreScanner analyzes the live game frame instead. HSV threshold for Pulse Wave Analyser glow, then ranks candidates by relative glow intensity (real fissure rocks glow brightest; decoys glow almost as bright but measurably less, and fill their silhouette less solidly). Confirmed targets get a marker drawn via [EDMCModernOverlay](https://github.com/N0Wick/EDMCModernOverlay).

This was not supposed to work surprisingly well, it's more of a proof-of-concept and just a way to have some visual tooling while doing mundane asteroid searching. Your own eyes are way better at this.

## Requirements

- [EDMC](https://github.com/EDCD/EDMarketConnector)
- [EDMCModernOverlay](https://github.com/N0Wick/EDMCModernOverlay) plugin installed and enabled
- Python packages: `pip install -r requirements.txt`
- Linux/Wayland (KDE Plasma): `xdotool`, `xwininfo`, GStreamer + PyGObject, `dbus-python` for portal screen capture. X11 sessions can use `mss` directly.

## Install

Drop the repo folder into your EDMC `plugins/` directory, rename to `CoreScanner`, restart EDMC. Toggle "Active" in the CoreScanner row on the EDMC main window.

## Tuning

All thresholds live in `cs_config.py` (HSV ranges, area/solidity/aspect filters, HUD exclusion bands, intensity cutoffs). Set `DEBUG_DUMP = True` to dump frames + masks to `~/CoreScanner_debug` for calibration against real screenshots.

## Status

Personal tool, tuned against my own setup. Not published to the EDMC plugin directory.
