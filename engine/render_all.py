#!/usr/bin/env python3
"""
Universal 1-command renderer, real-time FFT spectrum analyzer, studio SFX synthesizer,
audio muxer, and category-aware Google Drive uploader for Lirik-Lagu.

Categories:
  - 01_vscode_neon   : Single-window 3D OLED VS Code Neon coding lyric video
  - 02_arch_hyprland : Arch Linux + Hyprland 4-Workspace showcase (Kitty/Fastfetch/btop++ -> Live Karaoke -> LazyVim -> tmux + spotify_player)

Examples:
  python3 engine/render_all.py songs/01_vscode_neon/05_conan_gray_heather.json --preview
  python3 engine/render_all.py songs/02_arch_hyprland/_template_arch_hyprland.json --preview
  python3 engine/render_all.py songs/02_arch_hyprland/01_artist_song.json --audio /tmp/song.mp3 --upload
  python3 engine/render_all.py songs/01_vscode_neon/02_lany_xxl.json --remux-audio /tmp/lany_xxl.mp3 --upload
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
THUMB_HTML = "file://" + os.path.join(REPO_ROOT, "engine", "thumbnail_template.html")
OUTPUT_FIX_FOLDER_ID = "11fcoRGcyJ0dCMhQ71rOl1_YJnIzKQRxJ"

CATEGORIES = {
    "01_vscode_neon": {
        "scene_html": "file://" + os.path.join(REPO_ROOT, "engine", "scene_template.html"),
        "render_fn": "window.renderFrame",
        "local_folder": "01. VS Code Neon",
        "drive_folder_id": "142YNQ7QqKGg_kDe9m0mOhcUQQx_ts3D2",
    },
    "02_arch_hyprland": {
        "scene_html": "file://" + os.path.join(REPO_ROOT, "engine", "hyprland_scene_template.html"),
        "render_fn": "window.renderAt",
        "local_folder": "02. Arch Hyprland",
        "drive_folder_id": "1N8bJoyfobY5ZgwMpCskrEzxHjbLW2VBt",
    },
}

FPS = 30
WIDTH = 1080
HEIGHT = 1920


def get_category_spec(config):
    cat = config.get("category", "01_vscode_neon")
    if cat not in CATEGORIES:
        raise ValueError(f"Unknown category '{cat}'. Expected one of: {list(CATEGORIES.keys())}")
    return cat, CATEGORIES[cat]


def parse_timestamp(ts_str):
    """Parse 'MM:SS.ms' or float seconds into float seconds."""
    if ts_str is None:
        return 0.0
    s = str(ts_str).strip()
    if ":" in s:
        parts = s.split(":")
        return float(parts[0]) * 60.0 + float(parts[1])
    return float(s)


def compute_audio_spectrum(song_audio_path, audio_start_sec, duration, fps=30, n_bands=24):
    """Compute real-time 24-band audio-reactive FFT equalizer levels [0..1] per video frame (pure Python)."""
    sr = 8000
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", f"{audio_start_sec:.3f}", "-t", f"{duration:.3f}",
        "-i", song_audio_path,
        "-ac", "1", "-ar", str(sr), "-f", "s16le", "-",
    ]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n_samples = len(raw) // 2
    if n_samples < 256:
        return []
    samples = struct.unpack(f"<{n_samples}h", raw[:n_samples * 2])

    # Logarithmic center frequencies from 75 Hz to 3500 Hz
    freqs = [75.0 * ((3500.0 / 75.0) ** (i / (n_bands - 1))) for i in range(n_bands)]
    win_size = 256
    # Precompute Hann window and Goertzel coefficients
    hann = [0.5 - 0.5 * math.cos(2.0 * math.pi * n / (win_size - 1)) for n in range(win_size)]
    coeffs = [2.0 * math.cos(2.0 * math.pi * (f / sr)) for f in freqs]

    total_frames = int(round(duration * fps))
    raw_frames = []
    band_peaks = [1e-6] * n_bands

    for f_idx in range(total_frames):
        center = int((f_idx / fps) * sr)
        start = max(0, min(n_samples - win_size, center - win_size // 2))
        chunk = [samples[start + i] * hann[i] / 32768.0 for i in range(win_size)]
        mags = []
        for b_idx, c in enumerate(coeffs):
            s0 = s1 = s2 = 0.0
            for x in chunk:
                s0 = x + c * s1 - s2
                s2 = s1
                s1 = s0
            power = max(0.0, s1 * s1 + s2 * s2 - c * s1 * s2)
            mag = math.sqrt(power)
            mags.append(mag)
            if mag > band_peaks[b_idx]:
                band_peaks[b_idx] = mag
        raw_frames.append(mags)

    # Normalize & smooth attack/release for lush LED equalizer motion
    smoothed = []
    prev = [0.1] * n_bands
    for mags in raw_frames:
        row = []
        for b in range(n_bands):
            norm = min(1.0, (mags[b] / max(1e-5, band_peaks[b] * 0.78)) ** 0.72)
            val = prev[b] * 0.35 + norm * 0.65 if norm >= prev[b] else prev[b] * 0.72 + norm * 0.28
            val = round(max(0.08, min(0.98, val)), 3)
            row.append(val)
        prev = row
        smoothed.append(row)
    return smoothed


def _collect_code_line_sfx(lines, keystrokes, ui_events):
    """Extract keystroke, squiggly, autocomplete/cmp, and pill SFX from any list of code/terminal lines."""
    for line in lines:
        if line.get("preExisting") or line.get("blank"):
            continue
        tokens = line.get("tokens", [])
        segments = line.get("segments", [])
        full_text = "".join(tok[0] for tok in tokens)

        def char_time(idx):
            for seg in segments:
                if seg["from"] <= idx < seg["to"]:
                    span = max(1, seg["to"] - seg["from"])
                    frac = (idx - seg["from"] + 0.5) / span
                    return seg["t0"] + (seg["t1"] - seg["t0"]) * frac
            return segments[-1]["t1"] if segments else 0.0

        for seg in segments:
            count = seg["to"] - seg["from"]
            if count <= 0:
                continue
            for i in range(count):
                c_idx = seg["from"] + i
                if c_idx >= len(full_text):
                    break
                ch = full_text[c_idx]
                if ch == " " and c_idx < 4:
                    continue
                ts = seg["t0"] + (seg["t1"] - seg["t0"]) * ((i + 0.5) / count)
                kind = "space" if ch == " " else ("punct" if ch in ";)}]" else "key")
                keystrokes.append({"t": round(ts, 4), "kind": kind, "ch": ch})

        if segments:
            keystrokes.append({"t": round(segments[-1]["t1"] + 0.04, 4), "kind": "enter", "ch": "\n"})

        # Squiggly underline trigger
        pos = 0
        for tok in tokens:
            t_len = len(tok[0])
            if len(tok) >= 3 and tok[2] == "squiggly" and segments:
                sq_t = char_time(min(pos + t_len - 1, len(full_text) - 1)) + 0.05
                ui_events.append((round(sq_t, 4), "squiggly"))
            pos += t_len

        # Autocomplete / Neovim CMP popup
        ac = line.get("autocomplete") or line.get("cmp")
        if ac:
            ui_events.append((round(float(ac["showAt"]), 4), "ac_open"))
            for stage in ac.get("selectStages", [])[1:]:
                ui_events.append((round(float(stage["t"]), 4), "ac_step"))

        # Inline pills -> distinct Warning / Error / Info SFX
        pill = line.get("pill")
        if pill:
            p_cls = pill.get("cls", "info")
            p_txt = pill.get("text", "").lower()
            if p_cls in ("rose", "error") or "err" in p_txt or "locked" in p_txt or "red flag" in p_txt or "💔" in p_txt or "🔒" in p_txt:
                p_kind = "error"
            elif p_cls == "warn" or "warn:" in p_txt or "⚠" in p_txt:
                p_kind = "warn"
            else:
                p_kind = "info"
            ui_events.append((round(float(pill["showAt"]), 4), p_kind))


def extract_sfx_events_from_config(config):
    """Extract exact millisecond keystroke, UI, warning, error, and workspace switch events for v1 or v2 JSON."""
    keystrokes = []
    ui_events = []  # (t, kind): warn, error, info, ac_open, ac_step, squiggly, ws_switch

    if config.get("category") == "02_arch_hyprland":
        ws = config.get("workspaces", {})
        _collect_code_line_sfx(ws.get("ws1", {}).get("lines", []), keystrokes, ui_events)
        _collect_code_line_sfx(ws.get("ws3", {}).get("lines", []), keystrokes, ui_events)
        _collect_code_line_sfx(ws.get("ws4", {}).get("lines", []), keystrokes, ui_events)

        # Workspace 2 karaoke pills & squiggly highlights
        for kline in ws.get("ws2", {}).get("lines", []):
            for w in kline.get("words", []):
                if w.get("squiggly"):
                    ui_events.append((round(float(w["t0"]) + 0.05, 4), "squiggly"))
            pill = kline.get("pill")
            if pill:
                p_cls = pill.get("cls", "rose")
                p_kind = "error" if p_cls in ("rose", "error") else ("warn" if p_cls == "warn" else "info")
                ui_events.append((round(float(pill["showAt"]), 4), p_kind))

        # Hyprland workspace transition keybind click + slide chime
        for seg in config.get("schedule", [])[1:]:
            ui_events.append((round(float(seg["t0"]), 4), "ws_switch"))
    else:
        _collect_code_line_sfx(config.get("lines", []), keystrokes, ui_events)

    # Deduplicate UI sounds within 0.25s (prefer ws_switch/error > warn > info)
    prio = {"ws_switch": 6, "error": 5, "warn": 4, "squiggly": 3, "info": 2, "ac_open": 1, "ac_step": 1}
    ui_events.sort(key=lambda x: x[0])
    filtered_ui = []
    for t, kind in ui_events:
        if filtered_ui and abs(t - filtered_ui[-1][0]) < 0.25 and kind in ("warn", "error", "squiggly", "info"):
            if prio[kind] > prio[filtered_ui[-1][1]]:
                filtered_ui[-1] = (t, kind)
        else:
            filtered_ui.append((t, kind))

    keystrokes.sort(key=lambda x: x["t"])
    return keystrokes, filtered_ui


def synthesize_studio_sfx(keystrokes, ui_events, wav_path, duration, sr=44100):
    """Synthesize crisp mechanical keyboard clicks + distinct IDE warning, error, autocomplete, info & Hyprland SFX."""
    n_samples = int(sr * duration)
    buf = [0.0] * n_samples
    rng = random.Random(42)

    # --- 1. Tactile Mechanical Keyboard (crisp 3-5kHz snap + warm thock body) ---
    for ev in keystrokes:
        start = int(ev["t"] * sr)
        if start < 0 or start >= n_samples:
            continue
        kind = ev["kind"]
        if kind == "enter":
            length = int(sr * 0.085)
            f_body, f_click, f_air, amp = rng.uniform(140, 175), rng.uniform(2800, 3500), rng.uniform(4800, 5800), 0.62
        elif kind == "space":
            length = int(sr * 0.068)
            f_body, f_click, f_air, amp = rng.uniform(165, 205), rng.uniform(3000, 3800), rng.uniform(5000, 6200), 0.50
        elif kind == "punct":
            length = int(sr * 0.052)
            f_body, f_click, f_air, amp = rng.uniform(240, 300), rng.uniform(3600, 4500), rng.uniform(5600, 6800), 0.44
        else:
            length = int(sr * 0.048)
            f_body, f_click, f_air, amp = rng.uniform(220, 310), rng.uniform(3300, 4400), rng.uniform(5200, 6600), rng.uniform(0.36, 0.48)

        end = min(n_samples, start + length)
        prev_noise = 0.0
        for i in range(end - start):
            tau = i / sr
            f_inst = f_body * (1.0 + 0.55 * math.exp(-tau * 220.0))
            body = math.sin(2.0 * math.pi * f_inst * tau) * math.exp(-tau * 78.0)

            raw_n = rng.uniform(-1.0, 1.0)
            hp_n = raw_n - 0.72 * prev_noise
            prev_noise = raw_n
            snap = (
                math.sin(2.0 * math.pi * f_click * tau) * 0.55
                + math.sin(2.0 * math.pi * f_air * tau) * 0.30
                + hp_n * 0.75
            ) * math.exp(-tau * 460.0)

            upstroke = 0.0
            if kind == "enter" and tau > 0.022:
                u_tau = tau - 0.022
                upstroke = 0.38 * math.sin(2.0 * math.pi * 2400.0 * u_tau) * math.exp(-u_tau * 360.0)

            buf[start + i] += amp * (body * 0.52 + snap * 0.62 + upstroke)

    def add_tone(t_sec, freq, dur_sec, amp, decay=14.0, harmonics=(1.0, 0.35, 0.14)):
        s_idx = int(t_sec * sr)
        if s_idx < 0 or s_idx >= n_samples:
            return
        e_idx = min(n_samples, s_idx + int(sr * dur_sec))
        for i in range(e_idx - s_idx):
            tau = i / sr
            env = (1.0 - math.exp(-tau * 420.0)) * math.exp(-tau * decay)
            val = sum(h_amp * math.sin(2.0 * math.pi * (freq * h_i) * tau) for h_i, h_amp in enumerate(harmonics, start=1))
            buf[s_idx + i] += amp * val * env

    # --- 2. Distinct IDE & Hyprland Workspace UI SFX ---
    for t_sec, kind in ui_events:
        if kind == "warn":
            add_tone(t_sec, 1318.5, 0.11, 0.34, decay=24.0, harmonics=(1.0, 0.45, 0.22))
            add_tone(t_sec + 0.085, 987.77, 0.18, 0.38, decay=15.0, harmonics=(1.0, 0.40, 0.18))
        elif kind == "squiggly":
            add_tone(t_sec, 1174.66, 0.12, 0.26, decay=26.0, harmonics=(1.0, 0.35, 0.15))
        elif kind == "error":
            add_tone(t_sec, 587.33, 0.13, 0.38, decay=18.0, harmonics=(1.0, 0.55, 0.30, 0.15))
            add_tone(t_sec, 698.46, 0.11, 0.22, decay=22.0, harmonics=(1.0, 0.40))
            add_tone(t_sec + 0.105, 440.00, 0.28, 0.44, decay=10.5, harmonics=(1.0, 0.52, 0.28, 0.14))
            add_tone(t_sec + 0.105, 523.25, 0.24, 0.24, decay=12.0, harmonics=(1.0, 0.35))
        elif kind == "info":
            add_tone(t_sec, 880.0, 0.16, 0.26, decay=18.0, harmonics=(1.0, 0.32, 0.12))
            add_tone(t_sec + 0.065, 1318.5, 0.22, 0.30, decay=13.0, harmonics=(1.0, 0.28, 0.10))
        elif kind == "ac_open":
            add_tone(t_sec, 740.0, 0.07, 0.24, decay=38.0, harmonics=(1.0, 0.30))
            add_tone(t_sec + 0.035, 1108.7, 0.09, 0.26, decay=32.0, harmonics=(1.0, 0.25))
        elif kind == "ac_step":
            add_tone(t_sec, 1975.5, 0.045, 0.24, decay=65.0, harmonics=(1.0, 0.25))
        elif kind == "ws_switch":
            # Crisp Super+N key press + sleek upward Hyprland workspace slide whoosh-chime
            add_tone(t_sec, 620.0, 0.09, 0.28, decay=28.0, harmonics=(1.0, 0.32))
            add_tone(t_sec + 0.055, 932.3, 0.14, 0.32, decay=18.0, harmonics=(1.0, 0.30, 0.12))
            add_tone(t_sec + 0.11, 1396.9, 0.20, 0.28, decay=14.0, harmonics=(1.0, 0.22))

    pcm = bytearray(n_samples * 2)
    for i, s in enumerate(buf):
        v = math.tanh(s * 1.15) * 0.94
        struct.pack_into("<h", pcm, i * 2, int(v * 32767))

    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)


def build_final_audio(song_audio_path, audio_start_sec, sfx_wav_path, duration, out_m4a, song_vol=0.76, sfx_vol=0.92, fade_out=1.8):
    """Trim song audio with smooth fade-in/out and blend studio coding SFX cleanly above the mix."""
    fade_out_start = max(0.0, duration - fade_out)
    if song_audio_path:
        fc = (
            f"[0:a]atrim=start={audio_start_sec:.3f}:duration={duration:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d=0.30,afade=t=out:st={fade_out_start:.3f}:d={fade_out:.2f},volume={song_vol:.2f}[song];"
            f"[1:a]highshelf=f=3200:g=3.5,volume={sfx_vol:.2f}[sfx];"
            f"[song][sfx]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:attack=3:release=40[out]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", song_audio_path, "-i", sfx_wav_path,
            "-filter_complex", fc, "-map", "[out]",
            "-c:a", "aac", "-b:a", "192k", out_m4a,
        ], check=True)
    else:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", sfx_wav_path, "-c:a", "aac", "-b:a", "192k", out_m4a,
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
    cat, spec = get_category_spec(config)
    dur = float(config["duration"])

    if cat == "02_arch_hyprland":
        sched = config.get("schedule", [])
        if len(sched) >= 4:
            sample_times = [
                round((sched[0]["t0"] + sched[0]["t1"]) * 0.55, 2),  # WS1 Kitty + Fastfetch + btop++
                round(sched[1]["t0"] + 0.45, 2),                     # Hyprland Super+2 Transition
                round((sched[1]["t0"] + sched[1]["t1"]) * 0.60, 2),  # WS2 Live Karaoke
                round((sched[2]["t0"] + sched[2]["t1"]) * 0.55, 2),  # WS3 LazyVim + CMP Docs
                round((sched[3]["t0"] + sched[3]["t1"]) * 0.55, 2),  # WS4 tmux + spotify_player
            ]
        else:
            sample_times = [round(dur * f, 2) for f in (0.12, 0.26, 0.42, 0.65, 0.85)]
    else:
        sample_times = [round(dur * f, 2) for f in (0.025, 0.30, 0.62, 0.94)]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-gpu-sandbox"])
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        cdp = page.context.new_cdp_session(page)
        page.goto(spec["scene_html"], wait_until="load")
        page.evaluate("document.fonts.ready")
        page.evaluate("cfg => window.loadSong(cfg)", config)
        for i, ts in enumerate(sample_times):
            page.evaluate(f"{spec['render_fn']}({ts})")
            res = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 90})
            fp = os.path.join(out_dir, f"preview_{i}_{ts:.2f}s.jpg")
            with open(fp, "wb") as f:
                f.write(base64.b64decode(res["data"]))
            print(f"[PREVIEW] {fp}", flush=True)
        browser.close()


def render_worker(args):
    worker_id, config, start_frame, end_frame, part_path = args
    _, spec = get_category_spec(config)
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
        page.goto(spec["scene_html"], wait_until="load")
        page.evaluate("document.fonts.ready")
        page.evaluate("cfg => window.loadSong(cfg)", config)

        for idx, frame in enumerate(range(start_frame, end_frame)):
            page.evaluate(f"{spec['render_fn']}({frame / FPS:.6f})")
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


def render_video(config, out_mp4, workers=2, song_audio=None, audio_start=None, song_vol=0.76, sfx_vol=0.92):
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    cat, _ = get_category_spec(config)
    t_all = time.time()
    duration = float(config["duration"])
    total_frames = int(round(duration * FPS))
    start_sec = parse_timestamp(audio_start if audio_start is not None else config.get("audioStart", 0.0))
    fade_out = float(config.get("audioFadeOut", 1.8))

    # Compute real audio-reactive FFT equalizer for Arch Hyprland btop++ workspace
    if cat == "02_arch_hyprland" and song_audio:
        t_fft = time.time()
        config["audioSpectrum"] = compute_audio_spectrum(song_audio, start_sec, duration, fps=FPS, n_bands=24)
        config["fps"] = FPS
        print(f"[FFT] Computed {len(config['audioSpectrum'])} audio-reactive frames in {time.time() - t_fft:.2f}s", flush=True)

    keystrokes, ui_events = extract_sfx_events_from_config(config)
    wav_path = "/tmp/lirik_lagu_sfx.wav"
    m4a_path = "/tmp/lirik_lagu_mix.m4a"
    synthesize_studio_sfx(keystrokes, ui_events, wav_path, duration=duration)
    build_final_audio(song_audio, start_sec, wav_path, duration, m4a_path, song_vol=song_vol, sfx_vol=sfx_vol, fade_out=fade_out)
    print(f"[AUDIO] {len(keystrokes)} keys + {len(ui_events)} UI/warn/error/ws SFX (song={bool(song_audio)}, start={start_sec:.2f}s)", flush=True)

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


def remux_audio_only(config, existing_mp4, song_audio, audio_start=None, song_vol=0.76, sfx_vol=0.92):
    """Instant ~2s audio upgrade: re-synthesizes fresh studio SFX from JSON and muxes with song onto existing MP4."""
    duration = float(config["duration"])
    start_sec = parse_timestamp(audio_start if audio_start is not None else config.get("audioStart", 0.0))
    fade_out = float(config.get("audioFadeOut", 1.8))
    sfx_wav = "/tmp/lirik_lagu_remux_sfx.wav"
    m4a_path = "/tmp/lirik_lagu_remux_mix.m4a"
    tmp_out = existing_mp4 + ".remux.mp4"

    keystrokes, ui_events = extract_sfx_events_from_config(config)
    synthesize_studio_sfx(keystrokes, ui_events, sfx_wav, duration=duration)
    build_final_audio(song_audio, start_sec, sfx_wav, duration, m4a_path, song_vol=song_vol, sfx_vol=sfx_vol, fade_out=fade_out)
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", existing_mp4, "-i", m4a_path,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "copy",
        "-shortest", "-movflags", "+faststart", tmp_out,
    ], check=True)
    os.replace(tmp_out, existing_mp4)
    print(f"[REMUX] {existing_mp4}: {len(keystrokes)} keys + {len(ui_events)} UI/warn/error/ws SFX + song@{start_sec:.2f}s", flush=True)


def upload_to_drive(config, folder_name, files):
    """Upload files into 00. Output Fix/<Category>/<folder_name>, updating existing files in-place."""
    _, spec = get_category_spec(config)
    parent_id = spec["drive_folder_id"]

    res = subprocess.run(
        ["gdrive", "readonly", "ls", parent_id, "--json"],
        capture_output=True, text=True, check=True,
    )
    items = json.loads(res.stdout) if res.stdout.strip() else []
    folder_id = next((i["id"] for i in items if i.get("name") == folder_name), None)

    if not folder_id:
        subprocess.run(
            ["gdrive", "mutate", "mkdir", folder_name, "--parent", parent_id],
            check=True,
        )
        res2 = subprocess.run(
            ["gdrive", "readonly", "ls", parent_id, "--json"],
            capture_output=True, text=True, check=True,
        )
        items2 = json.loads(res2.stdout) if res2.stdout.strip() else []
        folder_id = next((i["id"] for i in items2 if i.get("name") == folder_name), None)
        if not folder_id:
            raise RuntimeError(f"Failed to locate created Drive folder '{folder_name}'")
        print(f"[DRIVE] Created folder '{spec['local_folder']}/{folder_name}' ({folder_id})", flush=True)
    else:
        print(f"[DRIVE] Using folder '{spec['local_folder']}/{folder_name}' ({folder_id})", flush=True)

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
    ap = argparse.ArgumentParser(description="Render 9:16 Lyric Video & Thumbnail (Category 1: VS Code Neon | Category 2: Arch Hyprland)")
    ap.add_argument("song_json", help="Path to songs/<category>/<song>.json")
    ap.add_argument("--thumb-only", action="store_true", help="Render only the 9:16 PNG thumbnail")
    ap.add_argument("--preview", action="store_true", help="Render preview JPG frames + thumbnail (fast ~3s check)")
    ap.add_argument("--upload", action="store_true", help="Upload/update rendered outputs in Google Drive 00. Output Fix/<Category>")
    ap.add_argument("--audio", help="Optional path to song audio file (mp3/wav/m4a) to trim and mux")
    ap.add_argument("--audio-start", help="Optional start timestamp MM:SS.ms (defaults to JSON audioStart)")
    ap.add_argument("--song-vol", type=float, default=0.76, help="Music volume when mixed with SFX (default 0.76)")
    ap.add_argument("--sfx-vol", type=float, default=0.92, help="Studio SFX volume when mixed with music (default 0.92)")
    ap.add_argument("--remux-audio", help="Fast ~2s studio SFX + song audio remux onto existing rendered MP4")
    ap.add_argument("--workers", type=int, default=max(1, min(4, os.cpu_count() or 2)))
    args = ap.parse_args()

    with open(args.song_json, "r", encoding="utf-8") as f:
        config = json.load(f)

    _, spec = get_category_spec(config)
    folder_name = config["output"]["driveFolder"]
    out_dir = os.path.join(REPO_ROOT, "output", spec["local_folder"], folder_name)
    out_png = os.path.join(out_dir, config["output"]["thumbnailFile"])
    out_mp4 = os.path.join(out_dir, config["output"]["videoFile"])

    if args.remux_audio:
        remux_audio_only(
            config, out_mp4, args.remux_audio,
            audio_start=args.audio_start, song_vol=args.song_vol, sfx_vol=args.sfx_vol,
        )
        if args.upload:
            upload_to_drive(config, folder_name, [out_mp4])
        return

    render_thumbnail(config, out_png)
    if args.thumb_only:
        if args.upload:
            upload_to_drive(config, folder_name, [out_png])
        return

    if args.preview:
        render_preview(config, os.path.join(out_dir, "preview"))
        return

    render_video(
        config, out_mp4, workers=args.workers, song_audio=args.audio,
        audio_start=args.audio_start, song_vol=args.song_vol, sfx_vol=args.sfx_vol,
    )
    if args.upload:
        upload_to_drive(config, folder_name, [out_mp4, out_png])


if __name__ == "__main__":
    main()
