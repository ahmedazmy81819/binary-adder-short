import asyncio, os, subprocess
import edge_tts
from playwright.async_api import async_playwright

SCENES = [
    ("How does a computer add 7 plus 9 using only switches?", 5.0),
    ("Every wire inside your chip is just a tiny switch: off is zero, on is one.", 5.5),
    ("Two logic gates do the math: X-O-R gives the sum, and AND gives the carry.", 6.0),
    ("When you add 1 plus 1 in binary, you get 1 0. Write 0, and carry the 1.", 6.0),
    ("Watch the carry ripple from right to left. 0 1 1 1 plus 1 0 0 1 equals 1 0 0 0 0.", 7.5),
    ("That equals 16. Zero and one. That is literally the whole trick.", 5.0),
]

VOICE = "en-US-ChristopherNeural"
FPS = 30
OUT_DIR = "build"
os.makedirs(OUT_DIR, exist_ok=True)

async def generate_audio():
    audio_files, durations = [], []
    for i, (text, min_dur) in enumerate(SCENES):
        mp3 = f"{OUT_DIR}/scene_{i}.mp3"
        await edge_tts.Communicate(text, VOICE, rate="+4%").save(mp3)
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", mp3],
            capture_output=True, text=True, check=True
        )
        durations.append(max(float(res.stdout.strip()) + 0.35, min_dur))
        audio_files.append(mp3)
    return audio_files, durations

async def render_video(audio_files, durations):
    frames_dir = f"{OUT_DIR}/frames"
    os.makedirs(frames_dir, exist_ok=True)
    frame_idx = 0
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1080, "height": 1920})
        await page.goto("file://" + os.path.abspath("index.html"), wait_until="networkidle")
        for s_idx, dur in enumerate(durations):
            total_frames = int(dur * FPS)
            for f in range(total_frames):
                await page.evaluate(f"window.setFrameState({s_idx}, {f / max(total_frames - 1, 1):.4f})")
                await page.screenshot(path=f"{frames_dir}/frame_{frame_idx:05d}.png")
                frame_idx += 1
        await browser.close()

    concat_list = f"{OUT_DIR}/audio_list.txt"
    with open(concat_list, "w") as f:
        for i, (mp3, dur) in enumerate(zip(audio_files, durations)):
            padded = f"{OUT_DIR}/scene_{i}_pad.wav"
            subprocess.run(["ffmpeg", "-y", "-i", mp3, "-af", f"apad=whole_dur={dur:.3f}", "-ar", "44100", "-ac", "2", padded], check=True)
            f.write(f"file '{os.path.abspath(padded)}'\n")

    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list, "-c", "copy", f"{OUT_DIR}/full_audio.wav"], check=True)
    subprocess.run([
        "ffmpeg", "-y", "-framerate", str(FPS), "-i", f"{frames_dir}/frame_%05d.png",
        "-i", f"{OUT_DIR}/full_audio.wav", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "binary_adder_short.mp4"
    ], check=True)

asyncio.run(render_video(*asyncio.run(generate_audio())))
