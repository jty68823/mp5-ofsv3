const REELS = [
    {id: "DgCJaThz3fm", name: "reel_1_volume_basics", desc: "Volume Profile Basics"},
    {id: "DgCHhSMT7eo", name: "reel_2_ofsv3_allin_large", desc: "OFSV3 All-In Large ①"},
    {id: "DgAEggizrr_", name: "reel_3_allin_basics", desc: "All-In Operation Basics"},
    {id: "Df8uLZUTo0q", name: "reel_4_emotional_index", desc: "Emotional Index"},
    {id: "Df9VoQOM_cM", name: "reel_5_aurum_note_market_crash", desc: "AURUM NOTE: Market Crash"},
    {id: "DfwY5JazEzS", name: "reel_6_ofsv3_allin_large2", desc: "OFSV3 All-In Large ②"},
    {id: "DfwYYSwTZEO", name: "reel_7_ofsv3_safe_type", desc: "OFSV3 Safe Type"},
    {id: "DfefsrhzaIJ", name: "reel_8_ofsv3_after_downtime", desc: "After 2-Week Downtime"},
    {id: "DeoL3gKTVD8", name: "reel_9_ofsv3_detailed_analysis", desc: "OFSV3 Large Detailed ③"},
    {id: "DeoHl7sTTTx", name: "reel_10_ofsv3_hands_off", desc: "OFSV3 Hands-Off Type"},
    {id: "DeWUBvITdaW", name: "reel_11_ofsv3_advanced_large", desc: "OFSV3 Large Advanced (4 Filters)"},
    {id: "DeV0UgKzdvT", name: "reel_12_ofsv3_vah_area", desc: "OFSV3 VaH Area"},
];

const BASE_DIR = "C:/Users/USER/ofsv3-research/.gstack/browse-reports/2026-11-29-reels-detailed";

async function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

async function extractReelFrames(reel) {
    const url = `https://www.instagram.com/huga_rux/reel/${reel.id}/`;
    console.log(`\n=== Processing ${reel.name}: ${reel.desc} ===`);

    await pg.goto(url);
    await sleep(3000);

    // Find video element
    const video = await pg.evaluate(() => {
        const v = document.querySelector('video');
        return v ? { duration: v.duration } : null;
    });

    if (!video) {
        console.log("No video found");
        return;
    }

    const duration = video.duration;
    console.log(`Video duration: ${duration.toFixed(1)}s`);

    // Capture frames at regular intervals
    const numFrames = Math.min(10, Math.ceil(duration / 5));
    for (let i = 0; i < numFrames; i++) {
        const t = Math.min((duration / numFrames) * i, duration - 0.5);

        await pg.evaluate((time) => {
            const v = document.querySelector('video');
            v.currentTime = time;
            v.play();
        }, t);

        await sleep(1500);

        await pg.evaluate(() => {
            const v = document.querySelector('video');
            v.pause();
        });

        await sleep(500);

        const frameName = `${reel.name}_frame_${t.toFixed(1).replace('.', '_')}s.jpg`;
        await pg.screenshot({ path: `${BASE_DIR}/${frameName}`, type: "jpeg", quality: 80 });
        console.log(`  Captured: ${frameName} at ${t.toFixed(1)}s`);
    }
}

async function main() {
    for (const reel of REELS) {
        try {
            await extractReelFrames(reel);
        } catch (e) {
            console.log(`Error processing ${reel.name}: ${e.message}`);
        }
    }
    console.log("\n=== ALL REELS PROCESSED ===");
}

main();