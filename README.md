# Lirik-Lagu — 3D Neon VS Code Lyric Video & Thumbnail Engine

Reusable, data-driven asset engine for producing vertical **1080×1920 @ 30fps (9:16)** 3D tilted OLED VS Code lyric videos (inspired by `@riandotnet`) + cohesive **9:16 thumbnails** for TikTok, Instagram Reels, and YouTube Shorts.

## Token-Saving Workflow (For New Songs)

You **never** need to rewrite HTML, CSS, JavaScript, or Python. To create a new song (`03. Artist - Title`):

1. **Create ONE compact JSON file** in `songs/` (copy `songs/02_lany_xxl.json` as a template):
   ```text
   songs/03_artist_song.json
   ```
2. **(Optional) Quick visual check (3 seconds)** — renders thumbnail + 4 key video frames:
   ```bash
   python3 engine/render_all.py songs/03_artist_song.json --preview
   ```
3. **Render Full HD Video + 9:16 Thumbnail & Upload straight to Google Drive (`00. Output Fix`)**:
   ```bash
   python3 engine/render_all.py songs/03_artist_song.json --upload
   ```

## Fresh VM Setup

```bash
bash scripts/setup.sh
```

## Project Structure

```text
Lirik-Lagu/
├── engine/
│   ├── scene_template.html       # Master 3D neon VS Code animation engine (reads JSON)
│   ├── thumbnail_template.html   # Master 9:16 thumbnail studio (reads JSON)
│   └── render_all.py             # Parallel FFmpeg + Playwright renderer + ASMR keyboard audio + Drive uploader
├── songs/
│   ├── 01_the_script_cant_be_moved.json
│   └── 02_lany_xxl.json
└── scripts/
    └── setup.sh                  # Installs ffmpeg, JetBrains Mono, Inter, Playwright
```

## Google Drive Reference IDs

- Root `LIRIK LAGU/`: `1wVjVgLDFhelSboOyH2OGK703xHpGDfuT`
- `00. Output Fix/`: `11fcoRGcyJ0dCMhQ71rOl1_YJnIzKQRxJ`
- `99. Referensi/`: `1bYdE5hmsZ41-ru53xCamIMd0zoy8D6-h`

## Token Classes Available in `songs/*.json`

| Class | Color | Best Used For |
|---|---|---|
| `t-kw` | Electric Violet (`#c084fc`) | Keywords (`export`, `if`, `return`, `&&`, `||`, `const`) |
| `t-var` | Mint Emerald (`#34d399`) | Subjects / Objects (`policeman`, `you`, `bloodstream`, `backseat`) |
| `t-fn` | Bright Cyan (`#38bdf8`) | Methods / Actions (`says`, `wakeUp`, `secrets`, `americana`) |
| `t-emo` | Neon Coral-Rose (`#fb7185`) | Emotional keywords (`notMoving`, `missing`, `forever`, `miss`) |
| `t-prop` | Ice Sky (`#7dd3fc`) | Properties / Values (`myGround`, `rains`, `wontEverTell`) |
| `t-str` | Warm Gold (`#facc15`) | Quoted lyrics (`"Son, you can't stay here"`, `"double XL"`) |
| `t-amber` | Warm Orange (`#fb923c`) | First-person / Highlights (`i`, `oneDay`, `forYou`) |
| `t-br1` / `t-br2` / `t-br3` | Rainbow Brackets | Nested `()`, `{}` |
| `t-punc` | Soft Lavender | `.`, `,`, `;`, `=` |

**Optional 3rd element extras on any token**: `"squiggly"` (yellow wavy warning underline), `"br-match"` (VS Code bracket highlight box), `"word-sel"` (blue word selection box).

**Optional line `pill` styles**: `"warn"`, `"ice"`, `"emerald"`, `"violet"`, `"rose"`.
