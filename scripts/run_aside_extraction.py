#!/usr/bin/env python3
"""
Run Aside frame extraction for all 12 reels sequentially.
Parses FRAME_DATA_START/END markers and saves frames as JPEG files.
"""

import subprocess
import json
import re
import os
import time

REELS = [
    ("DgCJaThz3fm", "reel_1_volume_basics", "Volume Profile Basics"),
    ("DgCHhSMT7eo", "reel_2_ofsv3_allin_large_1", "OFSV3 All-In Large ①"),
    ("DgAEggizrr_", "reel_3_allin_basics", "All-In Operation Basics (Nanzin)"),
    ("Df8uLZUTo0q", "reel_4_emotional_index", "Emotional Index"),
    ("Df9VoQOM_cM", "reel_5_aurum_note_crash", "AURUM NOTE: Market Crash"),
    ("DfwY5JazEzS", "reel_6_ofsv3_allin_large_2", "OFSV3 All-In Large ②"),
    ("DfwYYSwTZEO", "reel_7_ofsv3_safe_type", "OFSV3 Safe Type"),
    ("DfefsrhzaIJ", "reel_8_after_downtime", "After 2-Week Downtime"),
    ("DeoL3gKTVD8", "reel_9_detailed_analysis", "OFSV3 Large Detailed ③"),
    ("DeoHl7sTTTx", "reel_10_hands_off", "OFSV3 Hands-Off Type"),
    ("DeWUBvITdaW", "reel_11_advanced_4filters", "OFSV3 Large Advanced (4 Filters)"),
    ("DeV0UgKzdvT", "reel_12_vah_area", "OFSV3 VaH Area"),
]

ASIDE_EXE = r"C:\Users\USER\AppData\Local\Aside\CLI\current\aside.exe"
BASE_DIR = r"C:\Users\USER\ofsv3-research\.gstack\aside-reels-2026-11-29"
FRAME_INTERVAL = 0.5

# Template for single reel extraction
REEL_TEMPLATE = '''
const reel = {id: "%s", name: "%s", desc: "%s"};
const FRAME_INTERVAL = 0.5;

console.log("--- %s: %s ---");

const pg = await openTab("https://www.instagram.com/huga_rux/reel/%s/");
await pg.goto("https://www.instagram.com/huga_rux/reel/%s/");
await new Promise(r => setTimeout(r, 4000));

const videoInfo = await pg.evaluate(() => {
    const v = document.querySelector('video');
    if (!v) return null;
    return { duration: v.duration, videoWidth: v.videoWidth, videoHeight: v.videoHeight };
});

if (!videoInfo) {
    console.log("ERROR: No video element");
    await closeTab(pg);
    throw new Error("No video");
}

const duration = videoInfo.duration;
console.log("Duration: " + duration.toFixed(2) + "s, " + videoInfo.videoWidth + "x" + videoInfo.videoHeight);

await pg.evaluate(() => { const v = document.querySelector('video'); v.pause(); v.currentTime = 0; });
await new Promise(r => setTimeout(r, 1000));

let frameCount = 0;
for (let t = 0; t < duration - 0.5; t += FRAME_INTERVAL) {
    await pg.evaluate((time) => {
        const v = document.querySelector('video');
        v.currentTime = time;
        v.play();
    }, t);
    await new Promise(r => setTimeout(r, 600));

    await pg.evaluate(() => { const v = document.querySelector('video'); v.pause(); });
    await new Promise(r => setTimeout(r, 200));

    const dataUrl = await pg.evaluate(() => {
        const v = document.querySelector('video');
        const canvas = document.createElement('canvas');
        canvas.width = v.videoWidth;
        canvas.height = v.videoHeight;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(v, 0, 0, canvas.width, canvas.height);
        return canvas.toDataURL('image/jpeg', 0.85);
    });

    const frameName = "%s_frame_" + t.toFixed(1).replace('.', '_') + "s";
    console.log("FRAME_DATA_START");
    console.log(JSON.stringify({ reel: "%s", name: frameName, dataUrl, timestamp: t }));
    console.log("FRAME_DATA_END");
    frameCount++;

    if (frameCount %% 15 === 0) {
        console.log("  Progress: " + frameCount + "/" + Math.ceil(duration/FRAME_INTERVAL) + " frames (" + t.toFixed(1) + "s)");
    }
}

const lastT = duration - 0.5;
await pg.evaluate((time) => { const v = document.querySelector('video'); v.currentTime = time; v.play(); }, lastT);
await new Promise(r => setTimeout(r, 600));
await pg.evaluate(() => { const v = document.querySelector('video'); v.pause(); });
await new Promise(r => setTimeout(r, 200));

const lastDataUrl = await pg.evaluate(() => {
    const v = document.querySelector('video');
    const canvas = document.createElement('canvas');
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(v, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.85);
});

const lastFrameName = "%s_frame_" + lastT.toFixed(1).replace('.', '_') + "s";
console.log("FRAME_DATA_START");
console.log(JSON.stringify({ reel: "%s", name: lastFrameName, dataUrl: lastDataUrl, timestamp: lastT }));
console.log("FRAME_DATA_END");
frameCount++;

console.log("COMPLETED: %s - " + frameCount + " frames");
await closeTab(pg);
'''

def run_reel_extraction(reel_id, reel_name, desc):
    """Run Aside extraction for a single reel."""
    script = REEL_TEMPLATE % (reel_id, reel_name, desc, reel_name, desc, reel_id, reel_id, reel_name, reel_name, reel_name, reel_name, reel_name)

    print(f"\n{'='*60}")
    print(f"Extracting: {reel_name} ({reel_id})")
    print(f"{'='*60}")

    # Write script to temp file
    script_path = os.path.join(BASE_DIR, f"temp_{reel_name}.js")
    with open(script_path, 'w', encoding='utf-8') as f:
        f.write(script)

    # Use Aside's file input mode: aside repl < filename
    cmd = f'"{ASIDE_EXE}" repl < "{script_path}"'

    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=300, cwd=BASE_DIR)
        return result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired:
        return "", "TIMEOUT", -1

def parse_and_save_frames(output, reel_name):
    """Parse FRAME_DATA_START/END markers and save frames."""
    pattern = r'FRAME_DATA_START\n(.*?)\nFRAME_DATA_END'
    matches = re.findall(pattern, output, re.DOTALL)

    saved = 0
    for match in matches:
        try:
            frame_data = json.loads(match.strip())
            name = frame_data['name']
            data_url = frame_data['dataUrl']

            # Extract base64
            if ',' in data_url:
                b64 = data_url.split(',')[1]
                img_data = bytes(b64, 'utf-8')
                import base64
                img_bytes = base64.b64decode(img_data)

                filepath = os.path.join(BASE_DIR, f"{name}.jpg")
                with open(filepath, 'wb') as f:
                    f.write(img_bytes)
                saved += 1
        except Exception as e:
            print(f"  Error saving frame: {e}")

    return saved

def main():
    os.makedirs(BASE_DIR, exist_ok=True)

    print("=== OFSV3 Reels Frame Extraction via Aside ===")
    print(f"Output: {BASE_DIR}")
    print(f"Total reels: {len(REELS)}")

    total_frames = 0

    for reel_id, reel_name, desc in REELS:
        stdout, stderr, rc = run_reel_extraction(reel_id, reel_name, desc)

        if rc != 0:
            print(f"  ERROR (rc={rc}): {stderr[:500]}")
            continue

        # Save frames
        saved = parse_and_save_frames(stdout, reel_name)
        total_frames += saved
        print(f"  Saved: {saved} frames")

        # Small delay between reels
        time.sleep(3)

    print(f"\n=== COMPLETE ===")
    print(f"Total frames saved: {total_frames}")
    print(f"Output directory: {BASE_DIR}")

if __name__ == '__main__':
    main()