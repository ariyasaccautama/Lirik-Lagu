#!/usr/bin/env python3
"""
Universal 1-command renderer, audio muxer, and Google Drive uploader for Lirik-Lagu.

Examples:
  python3 engine/render_all.py songs/03_the_1975_about_you.json --preview
  python3 engine/render_all.py songs/03_the_1975_about_you.json --upload
  python3 engine/render_all.py songs/03_the_1975_about_you.json --audio /path/to/about_you.mp3 --upload
  python3 engine/render_all.py songs/03_the_1975_about_you.json --remux-audio /path/to/about_you.mp3 --upload
"""
import argparse
import base64
import json
import math
import multiprocessing as mp
import os
import random
import struct
import subprocess
import time
import wave
from playwright.sync_api import sync_playwright

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENE_HTML = "file://" + os.path.join(REPO_ROOT, "engine", "scene_template.html")
THUMB_HTML = "file://" + os.path.join(REPO_ROOT, "engine", "thumbnail_template.html")
OUTPUT_FIX_FOLDER_ID = "11fcoRGcyJ0dCMhQ71rOl1_YJnIzKQRxJ"

FPS = 30
WIDTH = 1080
HEIGHT = 1920


def parse_timestamp(ts_str):
    """Parse 'MM:SS.ms' or float seconds into float seconds."""
    if ts_str is None:
        return 0.0
    s = str(ts_str).strip()
    if ":" in s:
        parts = s.split(":")
        return float(parts[0]) * 60.0 + float(parts[1])
    return float(s)


def synthesize_keyboard_audio(events, pill_times, wav_path, duration, sr=44100):
    n_samples = int(sr * duration)
    buf = [0.0] * n_samples
    rng = random.Random(42)

    def add_thock(t_sec, kind="key"):
        start = int(t_sec * sr)
        if start < 0 or start >= n_samples:
            return
        if kind == "enter":
            length, f_body, f_click, amp = int(sr * 0.075), rng.uniform(135, 165), rng.uniform(2100, 2600), 0.22
        elif kind == "space":
            length, f_body, f_click, amp = int(sr * 0.060), rng.uniform(165, 200), rng.uniform(2400, 3000), 0.16
        elif kind == "punct":
            length, f_body, f_click, amp = int(sr * 0.045), rng.uniform(230, 280), rng.uniform(3000, 3700), 0.13
        else:
            length, f_body, f_click, amp = int(sr * 0.042), rng.uniform(210, 290), rng.uniform(2600, 3600), rng.uniform(0.09, 0.14)

        end = min(n_samples, start + length)
        for i in range(end - start):
            tau = i / sr
            body = math.sin(2.0 * math.pi * f_body * tau) * math.exp(-tau * 75.0)
            click = (math.sin(2.0 * math.pi * f_click * tau) * 0.45 + rng.uniform(-0.55, 0.55)) * math.exp(-tau * 420.0)
            buf[start + i] += amp * (body * 0.72 + click * 0.35)

    for ev in events:
        add_thock(ev["t"], ev["kind"])

    for pt in pill_times:
        start = int(pt * sr)
        end = min(n_samples, start + int(sr * 0.22))
        for i in range(end - start):
            tau = i / sr
            env = math.exp(-tau * 18.0) * (1.0 - math.exp(-tau * 180.0))
            tone = math.sin(2.0 * math.pi * 880.0 * tau) * 0.6 + math.sin(2.0 * math.pi * 1318.5 * tau) * 0.4
            buf[start + i] += 0.045 * tone * env

    pcm = bytearray(n_samples * 2)
    for i, s in enumerate(buf):
        struct.pack_into("<h", pcm, i * 2, int(max(-0.95, min(0.95, s)) * 32767))

    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)


def build_final_audio(song_audio_path, audio_start_sec, kb_wav_path, duration, out_m4a, kb_mix=0.14, fade_out=1.8):
    """Trim song audio at audio_start_sec with smooth fade-in/out and blend subtle keyboard clicks."""
    fade_out_start = max(0.0, duration - fade_out)
    if song_audio_path:
        fc = (
            f"[0:a]atrim=start={audio_start_sec:.3f}:duration={duration:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d=0.30,afade=t=out:st={fade_out_start:.3f}:d={fade_out:.2f},volume=0.95[song];"
            f"[1:a]volume={kb_mix:.2f}[kb];"
            f"[song][kb]amix=inputs=2:duration=first:normalize=0[out]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", song_audio_path, "-i", kb_wav_path,
            "-filter_complex", fc, "-map", "[out]",
            "-c:a", "aac", "-b:a", "192k", out_m4a,
        ], check=True)
    else:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", kb_wav_path, "-c:a", "aac", "-b:a", "192k", out_m4a,
        ], check=True)


def render_thumbnail(config, out_png):
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-gpu-sandbox"])
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        page.goto(THUMB_HTML, wait_until="load")
        page.evaluate("document.fonts.ready")
        page.evaluate("cfg => window.loadSong(cfg)", config)
        page.screenshot(path=out_png, type="png")
        browser.close()
    print(f"[THUMB] Saved {out_png}", flush=True)


def render_preview(config, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    dur = float(config["duration"])
    sample_times = [round(dur * f, 2) for f in (0.025, 0.30, 0.62, 0.94)]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-gpu-sandbox"])
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        cdp = page.context.new_cdp_session(page)
        page.goto(SCENE_HTML, wait_until="load")
        page.evaluate("document.fonts.ready")
        page.evaluate("cfg => window.loadSong(cfg)", config)
        for i, ts in enumerate(sample_times):
            page.evaluate(f"window.renderFrame({ts})")
            res = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 90})
            fp = os.path.join(out_dir, f"preview_{i}_{ts:.2f}s.jpg")
            with open(fp, "wb") as f:
                f.write(base64.b64decode(res["data"]))
            print(f"[PREVIEW] {fp}", flush=True)
        browser.close()


def render_worker(args):
    worker_id, config, start_frame, end_frame, part_path = args
    t0 = time.time()
    count = end_frame - start_frame
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(FPS), "-i", "-",
        "-c:v", "libx264", "-preset", "fast", "-crf", "17",
        "-pix_fmt", "yuv420p", "-r", str(FPS), part_path,
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-gpu-sandbox", "--disable-dev-shm-usage"],
        )
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        cdp = page.context.new_cdp_session(page)
        page.goto(SCENE_HTML, wait_until="load")
        page.evaluate("document.fonts.ready")
        page.evaluate("cfg => window.loadSong(cfg)", config)

        for idx, frame in enumerate(range(start_frame, end_frame)):
            page.evaluate(f"window.renderFrame({frame / FPS:.6f})")
            res = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 92})
            proc.stdin.write(base64.b64decode(res["data"]))
            if (idx + 1) % 150 == 0 or idx + 1 == count:
                dt = time.time() - t0
                fps_eff = (idx + 1) / max(0.01, dt)
                eta = (count - (idx + 1)) / max(0.01, fps_eff)
                print(f"[Worker {worker_id}] {idx + 1}/{count} ({fps_eff:.2f} fps, ETA {eta:.1f}s)", flush=True)

        browser.close()

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed in worker {worker_id}")
    return part_path


def render_video(config, out_mp4, workers=2, song_audio=None, audio_start=None, kb_mix=0.14):
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    t_all = time.time()
    duration = float(config["duration"])
    total_frames = int(round(duration * FPS))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        page.goto(SCENE_HTML, wait_until="load")
        page.evaluate("cfg => window.loadSong(cfg)", config)
        events = page.evaluate("window.getKeystrokeEvents()")
        pill_times = page.evaluate("window.getPillTimes()")
        browser.close()

    wav_path = "/tmp/lirik_lagu_kb.wav"
    m4a_path = "/tmp/lirik_lagu_mix.m4a"
    synthesize_keyboard_audio(events, pill_times, wav_path, duration=duration)
    start_sec = parse_timestamp(audio_start if audio_start is not None else config.get("audioStart", 0.0))
    fade_out = float(config.get("audioFadeOut", 1.8))
    build_final_audio(song_audio, start_sec, wav_path, duration, m4a_path, kb_mix=kb_mix, fade_out=fade_out)
    print(f"[AUDIO] {len(events)} keystrokes + {len(pill_times)} chimes (song={bool(song_audio)}, start={start_sec:.2f}s)", flush=True)

    chunk = total_frames // workers
    tasks, parts = [], []
    for w in range(workers):
        sf = w * chunk
        ef = total_frames if w == workers - 1 else (w + 1) * chunk
        pp = f"/tmp/lirik_lagu_part_{w}.mp4"
        parts.append(pp)
        tasks.append((w, config, sf, ef, pp))

    with mp.Pool(processes=workers) as pool:
        pool.map(render_worker, tasks)

    concat_txt = "/tmp/lirik_lagu_concat.txt"
    with open(concat_txt, "w") as f:
        for pp in parts:
            f.write(f"file '{pp}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", concat_txt,
        "-i", m4a_path,
        "-c:v", "copy", "-c:a", "copy",
        "-shortest", "-movflags", "+faststart", out_mp4,
    ], check=True)
    mb = os.path.getsize(out_mp4) / (1024 * 1024)
    print(f"[VIDEO] Saved {out_mp4} ({mb:.2f} MB) in {time.time() - t_all:.1f}s", flush=True)


def remux_audio_only(config, existing_mp4, song_audio, audio_start=None, kb_mix=0.14):
    """Instant 1-second audio swap onto an already-rendered MP4 without re-rendering frames."""
    duration = float(config["duration"])
    start_sec = parse_timestamp(audio_start if audio_start is not None else config.get("audioStart", 0.0))
    kb_wav = "/tmp/lirik_lagu_remux_kb.wav"
    m4a_path = "/tmp/lirik_lagu_remux_mix.m4a"
    tmp_out = existing_mp4 + ".remux.mp4"

    # Extract existing keyboard audio track from existing_mp4
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", existing_mp4, "-vn", "-ac", "1", "-ar", "44100", kb_wav], check=True)
    build_final_audio(song_audio, start_sec, kb_wav, duration, m4a_path, kb_mix=kb_mix)
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", existing_mp4, "-i", m4a_path,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "copy",
        "-shortest", "-movflags", "+faststart", tmp_out,
    ], check=True)
    os.replace(tmp_out, existing_mp4)
    print(f"[REMUX] Updated audio on {existing_mp4} (song start {start_sec:.2f}s)", flush=True)


def upload_to_drive(folder_name, files):
    """Upload files into 00. Output Fix/<folder_name>, updating existing files in-place (zero duplicates!)."""
    res = subprocess.run(
        ["gdrive", "readonly", "ls", OUTPUT_FIX_FOLDER_ID, "--json"],
        capture_output=True, text=True, check=True,
    )
    items = json.loads(res.stdout) if res.stdout.strip() else []
    folder_id = next((i["id"] for i in items if i.get("name") == folder_name), None)

    if not folder_id:
        subprocess.run(
            ["gdrive", "mutate", "mkdir", folder_name, "--parent", OUTPUT_FIX_FOLDER_ID],
            check=True,
        )
        res2 = subprocess.run(
            ["gdrive", "readonly", "ls", OUTPUT_FIX_FOLDER_ID, "--json"],
            capture_output=True, text=True, check=True,
        )
        items2 = json.loads(res2.stdout) if res2.stdout.strip() else []
        folder_id = next((i["id"] for i in items2 if i.get("name") == folder_name), None)
        if not folder_id:
            raise RuntimeError(f"Failed to locate created Drive folder '{folder_name}'")
        print(f"[DRIVE] Created folder '{folder_name}' ({folder_id})", flush=True)
    else:
        print(f"[DRIVE] Using folder '{folder_name}' ({folder_id})", flush=True)

    existing_res = subprocess.run(
        ["gdrive", "readonly", "ls", folder_id, "--json"],
        capture_output=True, text=True, check=True,
    )
    existing = {i["name"]: i["id"] for i in (json.loads(existing_res.stdout) if existing_res.stdout.strip() else [])}

    for fp in files:
        if not os.path.exists(fp):
            continue
        name = os.path.basename(fp)
        if name in existing:
            subprocess.run(["gdrive", "mutate", "update", existing[name], fp], check=True)
            print(f"[DRIVE] Updated in-place: {name} ({existing[name]})", flush=True)
        else:
            subprocess.run(["gdrive", "mutate", "upload", fp, "--parent", folder_id], check=True)
            print(f"[DRIVE] Uploaded new: {name}", flush=True)


def main():
    ap = argparse.ArgumentParser(description="Render 3D Neon VS Code Lyric Video & 9:16 Thumbnail from JSON")
    ap.add_argument("song_json", help="Path to songs/<song>.json")
    ap.add_argument("--thumb-only", action="store_true", help="Render only the 9:16 PNG thumbnail")
    ap.add_argument("--preview", action="store_true", help="Render 4 preview JPG frames + thumbnail (fast check)")
    ap.add_argument("--upload", action="store_true", help="Upload/update rendered outputs in Google Drive 00. Output Fix")
    ap.add_argument("--audio", help="Optional path to song audio file (mp3/wav/m4a) to trim and mux")
    ap.add_argument("--audio-start", help="Optional start timestamp MM:SS.ms (defaults to JSON audioStart)")
    ap.add_argument("--kb-mix", type=float, default=0.14, help="Keyboard click volume when mixing with song audio (0 to mute)")
    ap.add_argument("--remux-audio", help="Fast 1s audio mux onto existing rendered MP4 without re-rendering video")
    ap.add_argument("--workers", type=int, default=max(1, min(4, os.cpu_count() or 2)))
    args = ap.parse_args()

    with open(args.song_json, "r", encoding="utf-8") as f:
        config = json.load(f)

    folder_name = config["output"]["driveFolder"]
    out_dir = os.path.join(REPO_ROOT, "output", folder_name)
    out_png = os.path.join(out_dir, config["output"]["thumbnailFile"])
    out_mp4 = os.path.join(out_dir, config["output"]["videoFile"])

    if args.remux_audio:
        remux_audio_only(config, out_mp4, args.remux_audio, audio_start=args.audio_start, kb_mix=args.kb_mix)
        if args.upload:
            upload_to_drive(folder_name, [out_mp4])
        return

    render_thumbnail(config, out_png)
    if args.thumb_only:
        if args.upload:
            upload_to_drive(folder_name, [out_png])
        return

    if args.preview:
        render_preview(config, os.path.join(out_dir, "preview"))
        return

    render_video(config, out_mp4, workers=args.workers, song_audio=args.audio, audio_start=args.audio_start, kb_mix=args.kb_mix)
    if args.upload:
        upload_to_drive(folder_name, [out_mp4, out_png])


if __name__ == "__main__":
    main()
