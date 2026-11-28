#!/usr/bin/env python3
"""Capture frames for reels 5-12 using direct browser commands."""

import subprocess
import time
import json

REELS = [
    ("Df9VoQOM_cM", "reel_5_aurum_note_market_crash", 48),
    ("DfwY5JazEzS", "reel_6_ofsv3_allin_large2", 19),
    ("DfwYYSwTZEO", "reel_7_ofsv3_safe_type", 17),
    ("DfefsrhzaIJ", "reel_8_ofsv3_after_downtime", 19),
    ("DeoL3gKTVD8", "reel_9_ofsv3_detailed_analysis", 20),
    ("DeoHl7sTTTx", "reel_10_ofsv3_hands_off", 18),
    ("DeWUBvITdaW", "reel_11_ofsv3_advanced_large", 22),
    ("DeV0UgKzdvT", "reel_12_ofsv3_vah_area", 17),
]

BASE_DIR = "C:/Users/USER/ofsv3-research/.gstack/browse-reports/2026-11-29-reels-detailed"
BROWSER = r"C:/Users/USER/.claude/skills/gstack/browse/dist/browse"

def run_cmd(cmd):
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60)
    return result.stdout.strip(), result.stderr.strip()

def capture_reel(reel_id, reel_name, duration):
    print(f"\n=== {reel_name} (duration: {duration}s) ===")

    # Navigate
    out, err = run_cmd(f'{BROWSER} goto "https://www.instagram.com/huga_rux/reel/{reel_id}/"')
    time.sleep(3)

    # Pause
    run_cmd(f'{BROWSER} js "const v = document.querySelector(\'video\'); v.pause(); v.currentTime = 0; true"')
    time.sleep(1)

    # Calculate capture points
    if duration <= 20:
        points = [0, duration * 0.33, duration * 0.66, duration - 1]
    else:
        points = [0, duration * 0.25, duration * 0.5, duration * 0.75, duration - 1]

    for i, t in enumerate(points):
        t = max(0, min(t, duration - 0.5))

        # Seek and play
        run_cmd(f'{BROWSER} js "const v = document.querySelector(\'video\'); v.currentTime = {t}; v.play(); setTimeout(() => v.pause(), 1500); true"')
        time.sleep(2)

        # Capture
        frame_name = f"{reel_name}_frame_{int(t)}s.jpg"
        out, err = run_cmd(f'{BROWSER} screenshot "{BASE_DIR}/{frame_name}"')
        print(f"  Captured: {frame_name} at {t:.1f}s")
        time.sleep(0.5)

if __name__ == '__main__':
    for reel_id, reel_name, duration in REELS:
        try:
            capture_reel(reel_id, reel_name, duration)
        except Exception as e:
            print(f"Error on {reel_name}: {e}")
    print("\n=== ALL REELS PROCESSED ===")