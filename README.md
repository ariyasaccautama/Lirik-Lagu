# Lirik-Lagu — Dual-Category 9:16 Coding Lyric Video & Thumbnail Engine (`@jerita.ria`)

Reusable, JSON-driven asset engine for producing vertical **1080×1920 @ 30fps (9:16)** lyric videos + cohesive **9:16 thumbnails** for TikTok, Instagram Reels, and YouTube Shorts, complete with **studio mechanical keyboard + IDE warning/error/autocomplete/workspace SFX** and **real-time FFT audio-reactive equalizer**.

---

## 2 Video Categories

| Category | Key (`"category"`) | Style & Visual Architecture | Drive Folder (`00. Output Fix/`) |
|---|---|---|---|
| **Category 1 — VS Code Neon** | `01_vscode_neon` | Single-window 3D tilted OLED VS Code Neon editor, rainbow syntax glow, floor reflections, IntelliSense autocomplete, squiggly warnings, live terminal | `01. VS Code Neon` (`142YNQ7QqKGg_kDe9m0mOhcUQQx_ts3D2`) |
| **Category 2 — Arch Hyprland** | `02_arch_hyprland` | Arch Linux + Hyprland 4-Workspace showcase with smooth `Super + 2/3/8` transitions & click ripple: **WS1** Kitty + Fastfetch + real FFT `btop++` equalizer → **WS2** Live Karaoke Glass Card → **WS3** LazyVim + Ghost Text + CMP Docs → **WS4** `tmux` Split (LazyVim + LSP Hover + VISUAL replace + `spotify_player · Rust TUI`) | `02. Arch Hyprland` (`1N8bJoyfobY5ZgwMpCskrEzxHjbLW2VBt`) |

---

## Token-Saving Workflow (For New Songs)

You **never** need to rewrite HTML, CSS, JavaScript, or Python. To produce a new song in either category:

1. **Create ONE compact JSON file** in the target category folder:
   - Category 1: `songs/01_vscode_neon/<nn>_artist_song.json` (copy any existing `01..05` JSON)
   - Category 2: `songs/02_arch_hyprland/<nn>_artist_song.json` (copy `_template_arch_hyprland.json`)
2. **(Optional) Quick visual check (~3 seconds)** — renders 9:16 thumbnail + key video frames (all 4 workspaces + transition for Category 2):
   ```bash
   python3 engine/render_all.py songs/02_arch_hyprland/01_artist_song.json --preview
   ```
3. **Render Full HD 1080×1920 Video + 9:16 Thumbnail + Audio Mix & Upload straight to the matching Google Drive Category**:
   ```bash
   python3 engine/render_all.py songs/02_arch_hyprland/01_artist_song.json --audio /tmp/song.mp3 --upload
   ```
4. **Fast ~2s Audio / SFX Remux** (re-synthesizes fresh studio keyboard + warning/error/autocomplete/workspace SFX onto an existing rendered MP4 without re-rendering frames):
   ```bash
   python3 engine/render_all.py songs/01_vscode_neon/02_lany_xxl.json --remux-audio /tmp/lany_xxl.mp3 --upload
   ```

---

## Fresh VM Setup

```bash
bash scripts/setup.sh
```

---

## Project Structure

```text
Lirik-Lagu/
├── engine/
│   ├── scene_template.html            # Category 1: 3D Neon VS Code renderer (v1)
│   ├── hyprland_scene_template.html   # Category 2: Arch Linux + Hyprland 4-Workspace renderer (v2)
│   ├── thumbnail_template.html        # Universal 9:16 thumbnail studio (supports v1 & v2)
│   └── render_all.py                  # Parallel FFmpeg + Playwright renderer, pure-Python FFT equalizer, studio SFX synthesizer & Drive uploader
├── songs/
│   ├── 01_vscode_neon/
│   │   ├── 01_the_script_cant_be_moved.json
│   │   ├── 02_lany_xxl.json
│   │   ├── 03_the_1975_about_you.json
│   │   ├── 04_sombr_back_to_friends.json
│   │   └── 05_conan_gray_heather.json
│   └── 02_arch_hyprland/
│       └── _template_arch_hyprland.json
└── scripts/
    └── setup.sh                       # Installs ffmpeg, JetBrains Mono, Inter, Playwright
```

---

## Google Drive Reference IDs

- Root `LIRIK LAGU/`: `1wVjVgLDFhelSboOyH2OGK703xHpGDfuT`
- `*Audio/`: `1dDtu4jR5aG6xU7AD9KZ0-d_i7zv6l7Ss`
- `00. Output Fix/`: `11fcoRGcyJ0dCMhQ71rOl1_YJnIzKQRxJ`
  - `01. VS Code Neon/`: `142YNQ7QqKGg_kDe9m0mOhcUQQx_ts3D2`
  - `02. Arch Hyprland/`: `1N8bJoyfobY5ZgwMpCskrEzxHjbLW2VBt`
- `99. Referensi/`: `1bYdE5hmsZ41-ru53xCamIMd0zoy8D6-h`
  - Category 1 Reference (`WhatsApp Video 2026-12-07 at 17.03.17.mp4`): `1cx8dKA0M9D2HpwdkNEaaoVWSVqXr7YRn`
  - Category 2 Reference (`WhatsApp Video 2026-12-09 at 00.48.41.mp4`): `1Y5rG5dhdGCz284j_pwt2SmVOB6p0a3Pd`

---

## Audio & Studio SFX Mix Spec

- **Music bed**: `song_vol=0.76` with smooth `0.30s` fade-in and configurable `audioFadeOut`.
- **Studio SFX**: `sfx_vol=0.92` with `+3.5 dB` high-shelf boost at `3200 Hz` + `alimiter=limit=0.95`:
  - Tactile mechanical keyboard clicks (3–5 kHz switch snap + pitch-dropping keycap thock + enter upstroke)
  - Warning double-blip (`warn`), squiggly ping (`squiggly`), descending heartbreak/error alert (`error`), crystalline glass chime (`info`), IntelliSense/CMP popup (`ac_open`/`ac_step`), and Hyprland workspace transition slide (`ws_switch`).

---

## Token Classes Available in `songs/**/*.json`

| Class | Color | Best Used For |
|---|---|---|
| `t-kw` | Electric Violet (`#c084fc`) | Keywords (`export`, `if`, `return`, `&&`, `||`, `const`) |
| `t-var` | Mint Emerald (`#34d399`) | Subjects / Objects (`policeman`, `you`, `bloodstream`, `backseat`) |
| `t-fn` | Bright Cyan (`#38bdf8`) | Methods / Actions (`says`, `wakeUp`, `secrets`, `americana`) |
| `t-emo` | Neon Coral-Rose (`#fb7185`) | Emotional keywords (`notMoving`, `missing`, `forever`, `miss`) |
| `t-italic-emo` | Italic Coral-Rose (`#fb7185`) | Expressive italic lyric lines in Category 2 LazyVim / tmux |
| `t-prop` | Ice Sky (`#7dd3fc`) | Properties / Values (`myGround`, `rains`, `wontEverTell`) |
| `t-str` | Warm Gold (`#facc15`) | Quoted lyrics (`"Son, you can't stay here"`, `"double XL"`) |
| `t-amber` | Warm Orange (`#fb923c`) | First-person / Highlights (`i`, `oneDay`, `forYou`) |
| `t-white` | Crisp White (`#f8fafc`) | Plain terminal prose lines in Category 2 Kitty workspace |
| `t-br1` / `t-br2` / `t-br3` | Rainbow Brackets | Nested `()`, `{}` |
| `t-punc` | Soft Lavender | `.`, `,`, `;`, `=` |
