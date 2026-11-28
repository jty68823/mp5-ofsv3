#!/usr/bin/env python3
"""Batch extract frames from reels 3-12."""

import subprocess
import time

REELS = [
    ("DgAEggizrr_", "reel_3_allin_basics", "All-In Operation Basics"),
    ("Df8uLZUTo0q", "reel_4_emotional_index", "Emotional Index"),
    ("Df9VoQOM_cM", "reel_5_aurum_note_market_crash", "AURUM NOTE: Market Crash"),
    ("DfwY5JazEzS", "reel_6_ofsv3_allin_large2", "OFSV3 All-In Large ②"),
    ("DfwYYSwTZEO", "reel_7_ofsv3_safe_type", "OFSV3 Safe Type"),
    ("DfefsrhzaIJ", "reel_8_ofsv3_after_downtime", "After 2-Week Downtime"),
    ("DeoL3gKTVD8", "reel_9_ofsv3_detailed_analysis", "OFSV3 Large Detailed ③"),
    ("DeoHl7sTTTx", "reel_10_ofsv3_hands_off", "OFSV3 Hands-Off Type"),
    ("DeWUBvITdaW", "reel_11_ofsv3_advanced_large", "OFSV3 Large Advanced (4 Filters)"),
    ("DeV0UgKzdvT", "reel_12_ofsv3_vah_area", "OFSV3 VaH Area"),
]

BASE_DIR = "C:/Users/USER/ofsv3-research/.gstack/browse-reports/2026-11-29-reels-detailed"
BROWSER = "C:/Users/USER/.claude/skills/gstack/browse/dist/browse"

def run_cmd(cmd):
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60)
    return result.stdout.strip(), result.stderr.strip()

def extract_reel(reel_id, reel_name, desc):
    print(f"\n=== {reel_name}: {desc} ===")

    # Navigate
    out, err = run_cmd(f'{BROWSER} goto "https://www.instagram.com/huga_rux/reel/{reel_id}/"')
    time.sleep(3)

    # Get duration
    out, err = run_cmd(f'{BROWSER} js "const v = document.querySelector(\'video\'); v ? {{duration: v.duration}} : \'no video\'"')
    print(f"  Video info: {out}")

    # Parse duration
    import json
    try:
        info = json.loads(out.split('\n')[-1])
        duration = info.get('duration', 30)
    except:
        duration = 30

    # Pause
    run_cmd(f'{BROWSER} js "const v = document.querySelector(\'video\'); v.pause(); v.currentTime = 0; true"')
    time.sleep(1)

    # Capture frames at intervals
    num_frames = min(8, max(3, int(duration / 4)))
    for i in range(num_frames):
        t = min((duration / num_frames) * i, duration - 0.5)

        # Seek and play
        run_cmd(f'{BROWSER} js "const v = document.querySelector(\'video\'); v.currentTime = {t}; v.play(); setTimeout(() => v.pause(), 1500); true"')
        time.sleep(2)

        # Capture
        frame_name = f"{reel_name}_frame_{t:.1f}s.jpg".replace('.', '_')
        out, err = run_cmd(f'{BROWSER} screenshot "{BASE_DIR}/{frame_name}"')
        print(f"  Captured: {frame_name} at {t:.1f}s ({out})")
        time.sleep(0.5)

if __name__ == '__main__':
    for reel_id, reel_name, desc in REELS:
        try:
            extract_reel(reel_id, reel_name, desc)
        except Exception as e:
            print(f"Error on {reel_name}: {e}")
    print("\n=== ALL REELS PROCESSED ===")