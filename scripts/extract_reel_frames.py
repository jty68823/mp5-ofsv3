#!/usr/bin/env python3
"""
Extract frames from all 12 Instagram reels to analyze arrow/order markers.
The reels contain chart videos with arrow markers indicating trade orders.
"""

import json

REELS = [
    {"id": "DgCJaThz3fm", "name": "reel_1_volume_basics", "desc": "Volume Profile Basics"},
    {"id": "DgCHhSMT7eo", "name": "reel_2_ofsv3_allin_large", "desc": "OFSV3 All-In Large ①"},
    {"id": "DgAEggizrr_", "name": "reel_3_allin_basics", "desc": "All-In Operation Basics"},
    {"id": "Df8uLZUTo0q", "name": "reel_4_emotional_index", "desc": "Emotional Index"},
    {"id": "Df9VoQOM_cM", "name": "reel_5_aurum_note_market_crash", "desc": "AURUM NOTE: Market Crash"},
    {"id": "DfwY5JazEzS", "name": "reel_6_ofsv3_allin_large2", "desc": "OFSV3 All-In Large ②"},
    {"id": "DfwYYSwTZEO", "name": "reel_7_ofsv3_safe_type", "desc": "OFSV3 Safe Type"},
    {"id": "DfefsrhzaIJ", "name": "reel_8_ofsv3_after_downtime", "desc": "After 2-Week Downtime"},
    {"id": "DeoL3gKTVD8", "name": "reel_9_ofsv3_detailed_analysis", "desc": "OFSV3 Large Detailed ③"},
    {"id": "DeoHl7sTTTx", "name": "reel_10_ofsv3_hands_off", "desc": "OFSV3 Hands-Off Type"},
    {"id": "DeWUBvITdaW", "name": "reel_11_ofsv3_advanced_large", "desc": "OFSV3 Large Advanced (4 Filters)"},
    {"id": "DeV0UgKzdvT", "name": "reel_12_ofsv3_vah_area", "desc": "OFSV3 VaH Area"},
]

# Time points to capture (seconds into video)
CAPTURE_TIMES = [0, 2, 5, 8, 11, 14, 17, 20, 23]  # Adjust based on video duration

def generate_extraction_script():
    """Generate the browser automation script."""
    script = '''
const REELS = ''' + json.dumps(REELS) + ''';
const CAPTURE_TIMES = ''' + json.dumps(CAPTURE_TIMES) + ''';
const BASE_DIR = "C:/Users/USER/ofsv3-research/.gstack/browse-reports/2026-11-29-reels-detailed";

async function extractReelFrames(reel) {
    const url = `https://www.instagram.com/huga_rux/reel/${reel.id}/`;
    console.log(`\\n=== Processing ${reel.name}: ${reel.desc} ===`);

    await pg.goto(url);
    await sleep(3000);

    // Find video element
    const video = await pg.evaluate(() => {
        const v = document.querySelector('video');
        return v ? { duration: v.duration, src: v.src } : null;
    });

    if (!video) {
        console.log("No video found");
        return;
    }

    console.log(`Video duration: ${video.duration.toFixed(1)}s`);

    // Capture frames at different timestamps
    for (const t of CAPTURE_TIMES) {
        if (t >= video.duration) break;

        await pg.evaluate((time) => {
            const v = document.querySelector('video');
            v.currentTime = time;
            v.play();
        }, t);

        await sleep(1500); // Wait for frame to render

        await pg.evaluate(() => {
            const v = document.querySelector('video');
            v.pause();
        });

        await sleep(500);

        const frameName = `${reel.name}_frame_${t.toString().padStart(2,'0')}s.jpg`;
        await pg.screenshot({ path: `${BASE_DIR}/${frameName}`, type: "jpeg", quality: 80 });
        console.log(`  Captured: ${frameName} at ${t}s`);
    }
}

async function main() {
    // Create directory
    await pg.evaluate(() => {});

    for (const reel of REELS) {
        try {
            await extractReelFrames(reel);
        } catch (e) {
            console.log(`Error processing ${reel.name}: ${e.message}`);
        }
    }

    console.log("\\n=== ALL REELS PROCESSED ===");
}

main();
'''
    return script

if __name__ == '__main__':
    script = generate_extraction_script()
    print(script)
    with open('C:/Users/USER/ofsv3-research/scripts/extract_frames.js', 'w') as f:
        f.write(script)
    print("\nScript saved to extract_frames.js")