# Branded Video Assembly — free sample

![Branded Video Assembly Kit 15s demo](./bva-demo-15s.gif)

A small, MIT-licensed slice of **[The Branded Video Assembly Kit](https://junsailab.gumroad.com/l/branded-video-assembly-kit)**: a safe-area
checker for ASS subtitle overlays plus one brand preset and two example
overlays (one that passes, one that fails).

> Not sure whether your titles and captions survive the Shorts, Reels and
> TikTok interfaces? Point `check_safe.py` at your `.ass` file and get a
> pixel-accurate answer in under a second — offline, with nothing but Python 3.

## What is in this repo

| File | What it is |
|---|---|
| `check_safe.py` | Standalone safe-area checker for `.ass` overlays (captions, titles, watermarks, lower thirds, vector drawings). Python 3 standard library only. |
| `minimal-dark.json` | The `minimal-dark` brand preset from the full kit: deep navy, amber accent, outline captions. |
| `example-good.ass` | A 1080×1920 overlay written by the kit: watermark, lower third and three wrapped caption cues — all inside the safe corridor. |
| `example-bad.ass` | The same canvas with three deliberate mistakes: a title under the top bar, a caption 60 px from the bottom edge, a tag in the right-hand action rail. |
| `LICENSE` | MIT. |

## Run it

```bash
python3 check_safe.py example-good.ass              # SAFE-PASS, exit 0
python3 check_safe.py example-bad.ass               # SAFE-FAIL, exit 1
python3 check_safe.py example-bad.ass --platform tiktok
python3 check_safe.py example-good.ass --json       # machine-readable report
python3 check_safe.py my.ass --zones my-zones.json  # override the UI margins
```

`--platform` accepts `all` (default), `none`, a comma list such as
`shorts,reels,tiktok`, or `youtube` for a 16:9 canvas.

Exit codes: `0` = SAFE-PASS, `1` = SAFE-FAIL, `2` = **NOT CHECKED** — the
file has no `Dialogue` events, none of its events produce a measurable box,
or `--platform none` selects no platform. NOT CHECKED is never reported as
a pass (`"status": "not_checked"`, `"pass": false`).

## The safe-area numbers

A box must stay inside `[left, W − right] × [top, H − bottom]`. Exclusion
margins in pixels on a 1080×1920 canvas:

| Profile | Top | Bottom | Left | Right |
|---|---:|---:|---:|---:|
| `shorts` | 180 | 420 | 48 | 120 |
| `reels` | 220 | 440 | 48 | 140 |
| `tiktok` | 140 | 500 | 48 | 140 |
| `youtube` (1920×1080) | 54 | 96 | 96 | 96 |

`all` takes the most conservative margin of every profile that matches the
canvas — on a vertical frame that is top 220, bottom 500, left 48, right 140
(a 792×1200 safe corridor at 1080×1920).

These are conservative, community-observed platform UI margins (December 2026).
Platforms change their layouts: edit the numbers in `check_safe.py` or pass
your own file:

```json
{
  "profiles": {
    "shorts": { "orientation": "vertical", "base": [1080, 1920], "top": 180, "bottom": 420, "left": 48, "right": 120 },
    "reels":  { "orientation": "vertical", "base": [1080, 1920], "top": 220, "bottom": 440, "left": 48, "right": 140 },
    "tiktok": { "orientation": "vertical", "base": [1080, 1920], "top": 140, "bottom": 500, "left": 48, "right": 140 },
    "youtube":{ "orientation": "horizontal", "base": [1920, 1080], "top": 54, "bottom": 96, "left": 96, "right": 96 }
  }
}
```

## How the boxes are measured

- Every `Dialogue` event gets a conservative bounding box: text width from
  Helvetica/Arial advance widths (+4 % safety margin, +9 % for serif fonts),
  line height 1.2 em, plus outline / box padding (and shadow).
- `\pos`, `\move` (both endpoints), `\an` / style alignment, `\fs`, `\fscx`,
  `\fscy`, `\fsp`, `\b`, `\bord`, `\xbord`, `\ybord`, `BorderStyle 3` boxes and
  `\p1…` vector drawings are all taken into account.
- Auto-wrapping styles (`WrapStyle 0/3`) are not simulated — write explicit
  `\N` line breaks and set `WrapStyle: 2` (the kit does this for you).
- The result is deliberately conservative: a PASS leaves you margin to spare.

## What the full kit adds

**[The Branded Video Assembly Kit](https://junsailab.gumroad.com/l/branded-video-assembly-kit)** (paid, single-seat commercial licence) is
one `brand.json` and one command:

```bash
python3 bva.py assemble brand.json --input raw.mp4 --out out/
```

→ `raw_16x9.mp4`, `raw_9x16.mp4`, overlay `.ass` files, thumbnail frames,
`chapters.txt`, and a JSON/TXT QC report:

- intro / outro title cards or clip segments, logo watermark, lower third
- burned-in captions auto-wrapped and auto-sized to the safe corridor
- 2-pass loudness normalisation to −14 LUFS / −1 dBTP
- 16:9 + 9:16 renders (crop or pad) from one source
- `validate`, `check-safe`, `assemble`, `batch` (CSV manifest) subcommands
- 4 presets: `minimal-dark`, `warm-editorial`, `bold-vertical`, `studio-clean`
- a 17-page field guide and a 193-check automated test suite

Safe-area checking in this repo is the same logic that runs inside the kit's
`assemble` step as part of its QC report.

**[Get the full kit on Gumroad →](https://junsailab.gumroad.com/l/branded-video-assembly-kit)** · [All JINKKO / Jun's AI Lab toolkits](https://junsailab.gumroad.com/)

## Licence

MIT — see `LICENSE`. Use it in your own videos and client work.
