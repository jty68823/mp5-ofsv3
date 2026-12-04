#!/usr/bin/env python3
"""
Create an HTML gallery for visual inspection of all 734 reel frames.
Allows quick scanning for arrow/order markers.
"""

import os
import json
from pathlib import Path

BASE_DIR = Path(r"C:\Users\USER\ofsv3-research\.gstack\aside-reels-2026-11-29")
OUTPUT_FILE = BASE_DIR / "frame_gallery.html"

REEL_INFO = {
    "reel_1_volume_basics": {"title": "Volume Profile Basics", "duration": 53.8, "type": "educational"},
    "reel_2_ofsv3_allin_large_1": {"title": "OFSV3 All-In Large ①", "duration": 22.6, "type": "live_trading"},
    "reel_3_allin_basics": {"title": "All-In Operation Basics (Nanzin)", "duration": 52.5, "type": "educational"},
    "reel_4_emotional_index": {"title": "Emotional Index", "duration": 54.0, "type": "psychology"},
    "reel_5_aurum_note_crash": {"title": "AURUM NOTE: Market Crash", "duration": 48.3, "type": "analysis"},
    "reel_6_ofsv3_allin_large_2": {"title": "OFSV3 All-In Large ②", "duration": 19.5, "type": "live_trading"},
    "reel_7_ofsv3_safe_type": {"title": "OFSV3 Safe Type", "duration": 17.3, "type": "live_trading"},
    "reel_8_after_downtime": {"title": "After 2-Week Downtime", "duration": 19.4, "type": "live_trading"},
    "reel_9_detailed_analysis": {"title": "OFSV3 Large Detailed ③", "duration": 19.7, "type": "live_trading"},
    "reel_10_hands_off": {"title": "OFSV3 Hands-Off Type", "duration": 18.4, "type": "live_trading"},
    "reel_11_advanced_4filters": {"title": "OFSV3 Large Advanced (4 Filters)", "duration": 22.2, "type": "live_trading"},
    "reel_12_vah_area": {"title": "OFSV3 VaH Area", "duration": 17.4, "type": "live_trading"},
}

def get_frame_files():
    """Get all frame files grouped by reel."""
    frames = {}
    for f in sorted(BASE_DIR.glob("*.jpg")):
        if f.name.startswith("temp_"):
            continue
        parts = f.name.split("_frame_")
        if len(parts) == 2:
            reel_name = parts[0]
            if reel_name not in frames:
                frames[reel_name] = []
            frames[reel_name].append(f)
    return frames

def generate_gallery():
    frames = get_frame_files()

    html = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>OFSV3 Reels Frame Gallery - 734 Frames</title>
    <style>
        * { box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            margin: 0; padding: 20px; background: #1a1a2e; color: #eee;
        }
        h1 { text-align: center; color: #00d9ff; margin-bottom: 10px; }
        .stats { text-align: center; color: #888; margin-bottom: 30px; }
        .reel-section { margin-bottom: 40px; border: 1px solid #333; border-radius: 8px; overflow: hidden; background: #16213e; }
        .reel-header {
            background: linear-gradient(90deg, #0f3460 0%, #1a1a2e 100%);
            padding: 15px 20px; border-bottom: 1px solid #333;
        }
        .reel-title { font-size: 1.2em; font-weight: bold; color: #00d9ff; }
        .reel-meta { font-size: 0.9em; color: #888; margin-top: 5px; }
        .frame-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
            gap: 10px;
            padding: 15px;
        }
        .frame-item {
            position: relative;
            aspect-ratio: 9/16;
            border-radius: 6px;
            overflow: hidden;
            background: #0f0f23;
            border: 2px solid transparent;
            transition: transform 0.2s, border-color 0.2s;
            cursor: pointer;
        }
        .frame-item:hover {
            transform: scale(1.02);
            border-color: #00d9ff;
            z-index: 10;
        }
        .frame-item.flagged { border-color: #ff4444; }
        .frame-img { width: 100%; height: 100%; object-fit: cover; display: block; }
        .frame-label {
            position: absolute; bottom: 0; left: 0; right: 0;
            background: rgba(0,0,0,0.8); color: #fff;
            font-size: 0.7em; padding: 4px 6px; text-align: center;
            font-family: monospace;
        }
        .frame-checkbox {
            position: absolute; top: 4px; right: 4px;
            width: 18px; height: 18px;
            accent-color: #ff4444;
            cursor: pointer;
        }
        .controls {
            position: fixed; bottom: 20px; right: 20px;
            background: #16213e; padding: 15px; border-radius: 8px;
            border: 1px solid #333; z-index: 100;
        }
        .controls button {
            background: #00d9ff; color: #1a1a2e; border: none;
            padding: 10px 20px; margin: 5px; border-radius: 4px;
            cursor: pointer; font-weight: bold;
        }
        .controls button:hover { background: #00b8d9; }
        .controls button.secondary { background: #ff4444; color: white; }
        .arrow-legend {
            position: fixed; top: 20px; right: 20px;
            background: #16213e; padding: 15px; border-radius: 8px;
            border: 1px solid #333; z-index: 100;
            font-size: 0.85em;
        }
        .arrow-legend h4 { margin: 0 0 10px; color: #00d9ff; }
        .arrow-legend .item { display: flex; align-items: center; gap: 8px; margin: 5px 0; }
        .arrow-legend .color { width: 16px; height: 16px; border-radius: 3px; }
        .modal {
            display: none; position: fixed; top: 0; left: 0; width: 100%; height: 100%;
            background: rgba(0,0,0,0.95); z-index: 1000;
            justify-content: center; align-items: center; flex-direction: column;
        }
        .modal img { max-width: 90%; max-height: 80%; }
        .modal-info { color: #00d9ff; margin-top: 15px; font-family: monospace; }
        .modal-close { position: absolute; top: 20px; right: 30px; color: #fff; font-size: 2em; cursor: pointer; }
    </style>
</head>
<body>
    <h1>🎯 OFSV3 Reels Frame Gallery</h1>
    <div class="stats" id="stats">Loading...</div>

    <div class="arrow-legend">
        <h4>🏷 Arrow Taxonomy</h4>
        <div class="item"><span class="color" style="background: #ff4444;"></span> ▼ RED = SHORT Entry</div>
        <div class="item"><span class="color" style="background: #44ff44;"></span> ▲ GREEN = LONG/Hedge Entry</div>
        <div class="item"><span class="color" style="background: #4488ff;"></span> ◆ BLUE = Partial TP</div>
        <div class="item"><span class="color" style="background: #888888;"></span> ■ GRAY = Full Exit</div>
        <div class="item"><span class="color" style="background: #ffdd44;"></span> ● YELLOW = Nanzin/Add</div>
        <div class="item"><span class="color" style="background: #dd44ff;"></span> ★ PURPLE = VAH/VAL</div>
        <div class="item"><span class="color" style="background: #888888; border: 1px dashed #fff;"></span> ✕ = Filter Block</div>
    </div>

    <div class="controls">
        <button onclick="exportFlags()">📥 Export Flagged Frames (JSON)</button>
        <button onclick="clearFlags()" class="secondary">🗑 Clear All Flags</button>
        <div style="margin-top:10px; color:#888; font-size:0.9em;">
            Flagged: <span id="flagCount">0</span> frames
        </div>
    </div>

    <div id="reelSections"></div>

    <div class="modal" id="modal" onclick="closeModal()">
        <span class="modal-close">&times;</span>
        <img id="modalImg" src="" alt="Full frame">
        <div class="modal-info" id="modalInfo"></div>
    </div>

<script>
const framesData = ''' + json.dumps(frames, default=str) + ''';

function init() {
    const container = document.getElementById('reelSections');
    let totalFrames = 0;

    for (const [reelName, frameFiles] of Object.entries(framesData)) {
        totalFrames += frameFiles.length;
        const info = REEL_INFO[reelName] || {};

        const section = document.createElement('div');
        section.className = 'reel-section';
        section.innerHTML = `
            <div class="reel-header">
                <div class="reel-title">${reelName}: ${info.title || ''}</div>
                <div class="reel-meta">
                    Duration: ${info.duration || '?'}s | Type: ${info.type || 'unknown'} | Frames: ${frameFiles.length}
                </div>
            </div>
            <div class="frame-grid" id="grid-${reelName}"></div>
        `;
        container.appendChild(section);

        const grid = section.querySelector('.frame-grid');
        frameFiles.forEach((file, idx) => {
            const item = document.createElement('div');
            item.className = 'frame-item';
            item.dataset.reel = reelName;
            item.dataset.frame = file.name;
            item.dataset.index = idx;
            item.innerHTML = `
                <img class="frame-img" src="${file.name}" loading="lazy" alt="${file.name}">
                <div class="frame-label">${file.name.replace('.jpg', '')}</div>
                <input type="checkbox" class="frame-checkbox" onchange="toggleFlag(this)">
            `;
            item.onclick = (e) => { if (e.target.type !== 'checkbox') openModal(item); };
            grid.appendChild(item);
        });
    }

    document.getElementById('stats').textContent = `Total: ${totalFrames} frames across ${Object.keys(framesData).length} reels`;
    updateFlagCount();
}

const REEL_INFO = ''' + json.dumps(REEL_INFO) + ''';

function toggleFlag(checkbox) {
    const item = checkbox.closest('.frame-item');
    if (checkbox.checked) {
        item.classList.add('flagged');
    } else {
        item.classList.remove('flagged');
    }
    updateFlagCount();
}

function updateFlagCount() {
    const count = document.querySelectorAll('.frame-item.flagged').length;
    document.getElementById('flagCount').textContent = count;
}

function openModal(item) {
    const modal = document.getElementById('modal');
    const img = document.getElementById('modalImg');
    const info = document.getElementById('modalInfo');
    img.src = item.querySelector('.frame-img').src;
    info.textContent = `${item.dataset.reel} | ${item.dataset.frame} | Index: ${item.dataset.index}`;
    modal.style.display = 'flex';
}

function closeModal() {
    document.getElementById('modal').style.display = 'none';
}

function exportFlags() {
    const flagged = [];
    document.querySelectorAll('.frame-item.flagged').forEach(item => {
        flagged.push({
            reel: item.dataset.reel,
            frame: item.dataset.frame,
            index: parseInt(item.dataset.index),
            timestamp: item.dataset.frame.match(/frame_([\d_]+)s/)?.[1].replace('_', '.') || 'unknown'
        });
    });

    const blob = new Blob([JSON.stringify(flagged, null, 2)], {type: 'application/json'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'flagged_frames.json';
    a.click();
    URL.revokeObjectURL(url);

    alert(`Exported ${flagged.length} flagged frames to flagged_frames.json`);
}

function clearFlags() {
    document.querySelectorAll('.frame-checkbox').forEach(cb => { cb.checked = false; });
    document.querySelectorAll('.frame-item').forEach(item => item.classList.remove('flagged'));
    updateFlagCount();
}

// Keyboard shortcuts
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeModal();
    if (e.key === 'f' && document.activeElement.tagName !== 'INPUT') {
        // Focus first unflagged frame
        const unflagged = document.querySelector('.frame-item:not(.flagged)');
        if (unflagged) unflagged.scrollIntoView({behavior: 'smooth', block: 'center'});
    }
});

// Initialize
document.addEventListener('DOMContentLoaded', init);
</script>
</body>
</html>'''

    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"Gallery created: {OUTPUT_FILE}")
    print(f"Total frames: {sum(len(v) for v in frames.values())}")

if __name__ == '__main__':
    generate_gallery()