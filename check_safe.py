#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_safe.py — a free, standalone safe-area checker for ASS subtitle overlays.

Part of the free sample for **The Branded Video Assembly Kit** (MIT licence).

It reads an .ass file, works out a conservative bounding box for every
Dialogue event (captions, titles, watermarks, lower thirds, even vector
drawings) and flags anything that spills into the parts of a vertical
1080x1920 frame that Shorts, Reels and TikTok cover with their own UI.

    python3 check_safe.py example-good.ass
    python3 check_safe.py example-bad.ass --platform tiktok
    python3 check_safe.py my.ass --platform all --json
    python3 check_safe.py my.ass --zones my-zones.json

Exit codes: 0 = SAFE-PASS (every box stays inside every requested safe area);
1 = SAFE-FAIL (at least one box is outside); 2 = NOT CHECKED (the file has
no Dialogue events or no measurable subtitle boxes, or no platform was
selected with --platform none). NOT CHECKED is never reported as a pass.

Only the Python 3 standard library is used. Widths are estimated from
Helvetica/Arial advance widths with a safety margin, so the result is
deliberately conservative: a PASS here means you have margin to spare.
Auto-wrapping styles (WrapStyle 0/3) are not simulated — use WrapStyle 2
with explicit \\N breaks (the kit writes WrapStyle 2).

Safe-area profiles (exclusion margins in px on a 1080x1920 canvas; the box
must stay inside [left, W - right] x [top, H - bottom]):

    shorts   top 180   bottom 420   left 48   right 120
    reels    top 220   bottom 440   left 48   right 140
    tiktok   top 140   bottom 500   left 48   right 140
    youtube  (16:9)  top 54  bottom 96  left 96  right 96   (1920x1080 base)

These are conservative, community-observed UI margins (December 2026) and
platforms change their layouts — edit the numbers or pass --zones.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

VERSION = "1.0.0"
LINE_H = 1.20
NUM = r"-?\d+(?:\.\d+)?"

PROFILES = {
    "shorts": {"orientation": "vertical", "base": [1080, 1920], "top": 180, "bottom": 420, "left": 48, "right": 120},
    "reels": {"orientation": "vertical", "base": [1080, 1920], "top": 220, "bottom": 440, "left": 48, "right": 140},
    "tiktok": {"orientation": "vertical", "base": [1080, 1920], "top": 140, "bottom": 500, "left": 48, "right": 140},
    "youtube": {"orientation": "horizontal", "base": [1920, 1080], "top": 54, "bottom": 96, "left": 96, "right": 96},
}

# Conservative Helvetica/Arial advance widths, per 1000 em
W_REG = {
    " ": 278, "!": 278, '"': 355, "#": 556, "$": 556, "%": 889, "&": 667, "'": 191, "(": 333, ")": 333,
    "*": 389, "+": 584, ",": 278, "-": 333, ".": 278, "/": 278, "0": 556, "1": 556, "2": 556, "3": 556,
    "4": 556, "5": 556, "6": 556, "7": 556, "8": 556, "9": 556, ":": 278, ";": 278, "<": 584, "=": 584,
    ">": 584, "?": 556, "@": 1015, "[": 278, "\\": 278, "]": 278, "^": 469, "_": 556, "`": 333, "{": 334,
    "|": 260, "}": 334, "~": 584,
    "A": 667, "B": 667, "C": 722, "D": 722, "E": 667, "F": 611, "G": 778, "H": 722, "I": 278, "J": 500,
    "K": 667, "L": 556, "M": 833, "N": 722, "O": 778, "P": 667, "Q": 778, "R": 722, "S": 667, "T": 611,
    "U": 722, "V": 667, "W": 944, "X": 667, "Y": 667, "Z": 611,
    "a": 556, "b": 556, "c": 500, "d": 556, "e": 556, "f": 278, "g": 556, "h": 556, "i": 222, "j": 222,
    "k": 500, "l": 222, "m": 833, "n": 556, "o": 556, "p": 556, "q": 556, "r": 333, "s": 500, "t": 278,
    "u": 556, "v": 500, "w": 722, "x": 500, "y": 500, "z": 500,
}
W_BOLD = {
    " ": 278, "!": 333, '"': 474, "#": 556, "$": 556, "%": 889, "&": 722, "'": 238, "(": 333, ")": 333,
    "*": 389, "+": 584, ",": 278, "-": 333, ".": 278, "/": 278, "0": 556, "1": 556, "2": 556, "3": 556,
    "4": 556, "5": 556, "6": 556, "7": 556, "8": 556, "9": 556, ":": 333, ";": 333, "<": 584, "=": 584,
    ">": 584, "?": 611, "@": 975, "[": 333, "\\": 278, "]": 333, "^": 584, "_": 556, "`": 333, "{": 389,
    "|": 280, "}": 389, "~": 584,
    "A": 722, "B": 722, "C": 722, "D": 722, "E": 667, "F": 611, "G": 778, "H": 722, "I": 278, "J": 556,
    "K": 722, "L": 611, "M": 833, "N": 722, "O": 778, "P": 667, "Q": 778, "R": 722, "S": 667, "T": 611,
    "U": 722, "V": 667, "W": 944, "X": 667, "Y": 667, "Z": 611,
    "a": 556, "b": 611, "c": 556, "d": 611, "e": 556, "f": 333, "g": 611, "h": 611, "i": 278, "j": 278,
    "k": 556, "l": 278, "m": 889, "n": 611, "o": 611, "p": 611, "q": 611, "r": 389, "s": 556, "t": 333,
    "u": 611, "v": 556, "w": 778, "x": 556, "y": 556, "z": 500,
}


def char_em(ch, bold=False):
    if ord(ch) < 128:
        return (W_BOLD if bold else W_REG).get(ch, 600 if bold else 560) / 1000.0
    return 1.0 if ord(ch) >= 0x2E80 else 0.78


def text_width(text, fs, bold=False, spacing=0.0, font_name=""):
    fl = (font_name or "").lower()
    serif = any(k in fl for k in ("serif", "georgia", "times", "garamond", "playfair", "merriweather", "book")) and "sans" not in fl
    factor = 1.09 if serif else 1.04
    w = sum(char_em(ch, bold) * fs * factor + spacing for ch in text)
    return w - spacing if (text and spacing) else w


def parse_override(block):
    d, i, n = {}, 0, len(block)
    while i < n:
        if block[i] != "\\":
            i += 1
            continue
        i += 1
        m = re.match(r"\d?[a-zA-Z]+", block[i:])
        if not m:
            i += 1
            continue
        name = m.group(0)
        i += len(name)
        if i < n and block[i] == "(":
            j = block.find(")", i)
            d[name] = block[i + 1:j] if j != -1 else block[i + 1:]
            i = (j + 1) if j != -1 else n
        elif i < n and block[i] == "&":
            j = block.find("&", i + 1)
            d[name] = block[i:j + 1] if j != -1 else block[i:]
            i = (j + 1) if j != -1 else n
        else:
            m2 = re.match(r"-?\d+(?:\.\d+)?", block[i:])
            if m2:
                d[name] = m2.group(0)
                i += len(m2.group(0))
            else:
                d[name] = "1"
    return d


def parse_ass(path):
    raw = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    info, styles, events = {}, {}, []
    style_fmt = event_fmt = None
    section = None
    for line0 in raw.replace("\r\n", "\n").split("\n"):
        line = line0.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line.lower()
            continue
        if section == "[script info]" and ":" in line:
            k, v = line.split(":", 1)
            info[k.strip().lower()] = v.strip()
        elif section and "styles" in section:
            if line.lower().startswith("format:"):
                style_fmt = [x.strip().lower() for x in line.split(":", 1)[1].split(",")]
            elif line.lower().startswith("style:") and style_fmt:
                vals = [x.strip() for x in line.split(":", 1)[1].split(",", len(style_fmt) - 1)]
                if len(vals) == len(style_fmt):
                    d = dict(zip(style_fmt, vals))
                    styles[d.get("name", "Default")] = d
        elif section and "events" in section:
            if line.lower().startswith("format:"):
                event_fmt = [x.strip().lower() for x in line.split(":", 1)[1].split(",")]
            elif line.lower().startswith("dialogue:") and event_fmt:
                vals = line.split(":", 1)[1].lstrip().split(",", len(event_fmt) - 1)
                if len(vals) == len(event_fmt):
                    events.append(dict(zip(event_fmt, vals)))
    return info, styles, events


def _f(v, default=0.0):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return default


def event_boxes(ev, styles, W, H):
    style = styles.get(ev.get("style", "Default"), {})
    raw = ev.get("text", "")
    over, lead, pos = {}, {}, 0
    for bm in re.finditer(r"\{([^}]*)\}", raw):
        over.update(parse_override(bm.group(1)))
        if bm.start() == pos:
            lead.update(parse_override(bm.group(1)))
            pos = bm.end()
    plain = re.sub(r"\{[^}]*\}", "", raw)

    font = style.get("fontname", "Arial")
    fs = _f(over.get("fs"), _f(style.get("fontsize"), 40))
    fscx = _f(over.get("fscx"), _f(style.get("scalex"), 100)) / 100.0
    fscy = _f(over.get("fscy"), _f(style.get("scaley"), 100)) / 100.0
    spacing = _f(over.get("fsp"), _f(style.get("spacing"), 0))
    bold = _f(style.get("bold"), 0) < 0
    if "b" in over:
        bold = _f(over["b"], 1) != 0
    an = int(_f(over.get("an"), _f(style.get("alignment"), 2)))
    bstyle = int(_f(style.get("borderstyle"), 1))
    outline = _f(style.get("outline"), 2)
    if "bord" in over:
        outline = _f(over["bord"], outline)
    if "xbord" in over:
        outline = _f(over["xbord"], outline)
    if "ybord" in over:
        outline = max(outline, _f(over["ybord"], outline))
    shadow = _f(style.get("shadow"), 0)
    ml, mr, mv = _f(style.get("marginl"), 0), _f(style.get("marginr"), 0), _f(style.get("marginv"), 0)
    p_level = int(_f(lead.get("p"), 0))

    positions = []
    if "pos" in over:
        nums = [float(x) for x in re.findall(NUM, over["pos"])]
        if len(nums) >= 2:
            positions = [(nums[0], nums[1])]
    elif "move" in over:
        nums = [float(x) for x in re.findall(NUM, over["move"])]
        if len(nums) >= 4:
            positions = [(nums[0], nums[1]), (nums[2], nums[3])]

    def anchor(px, py):
        if px is not None:
            return px, py
        col, row = (an - 1) % 3, (an - 1) // 3
        x = ml if col == 0 else (W - mr if col == 2 else (ml + W - mr) / 2.0)
        y = H - mv if row == 0 else (mv if row == 2 else H / 2.0)
        return x, y

    if p_level > 0:
        nums = [float(x) for x in re.findall(NUM, plain)]
        if len(nums) < 2:
            return []
        xs, ys = nums[0::2], nums[1::2]
        sc = 2.0 ** (p_level - 1)
        bw, bh = max(xs) - min(xs), max(ys) - min(ys)
        out = []
        for px, py in (positions or [(None, None)]):
            ax, ay = anchor(px, py)
            col, row = (an - 1) % 3, (an - 1) // 3
            ox = ax - (min(xs) + bw / 2.0) * sc if col == 1 else (ax - max(xs) * sc if col == 2 else ax + min(xs) * sc)
            oy = ay - (min(ys) + bh / 2.0) * sc if row == 1 else (ay + min(ys) * sc if row == 2 else ay - max(ys) * sc)
            out.append([ox, oy, ox + bw * sc, oy + bh * sc])
        return out

    txt = plain.replace(r"\h", " ").replace(r"\N", "\n").replace(r"\n", " ")
    if not txt.strip():
        return []
    lines = txt.split("\n")
    pad = outline if bstyle == 3 else outline + shadow
    tw = max(text_width(ln, fs, bold, spacing, font) * fscx for ln in lines)
    th = len(lines) * fs * LINE_H * fscy
    out = []
    for px, py in (positions or [(None, None)]):
        ax, ay = anchor(px, py)
        col, row = (an - 1) % 3, (an - 1) // 3
        x0, x1 = (ax - pad, ax + tw + pad) if col == 0 else ((ax - tw / 2 - pad, ax + tw / 2 + pad) if col == 1 else (ax - tw - pad, ax + pad))
        y0, y1 = (ay - th - pad, ay + pad) if row == 0 else ((ay - th / 2 - pad, ay + th / 2 + pad) if row == 1 else (ay - pad, ay + th + pad))
        out.append([x0, y0, x1, y1])
    return out


def overflow(box, zone, W, H):
    sl, st, sr, sb = zone["left"], zone["top"], W - zone["right"], H - zone["bottom"]
    x0, y0, x1, y1 = box
    dl, dr, dt, db = max(0.0, sl - x0), max(0.0, x1 - sr), max(0.0, st - y0), max(0.0, y1 - sb)
    edges = [n for n, v in (("left", dl), ("right", dr), ("top", dt), ("bottom", db)) if v > 0]
    inter = max(0.0, min(x1, sr) - max(x0, sl)) * max(0.0, min(y1, sb) - max(y0, st))
    return {"px": int(math.ceil(max(dl, dr, dt, db) - 1e-6)), "area": int(round((x1 - x0) * (y1 - y0) - inter)), "edges": edges}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Standalone ASS safe-area checker (Shorts / Reels / TikTok / YouTube).")
    ap.add_argument("ass_file")
    ap.add_argument("--platform", default="all", help="all | none | shorts,reels,tiktok | youtube (default: all)")
    ap.add_argument("--zones", help="JSON file with a 'profiles' object (see README)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--version", action="version", version="check_safe.py %s" % VERSION)
    a = ap.parse_args(argv)

    profiles = PROFILES
    if a.zones:
        profiles = json.loads(Path(a.zones).read_text(encoding="utf-8")).get("profiles", {})
    info, styles, events = parse_ass(a.ass_file)
    W, H = int(round(_f(info.get("playresx"), 1920))), int(round(_f(info.get("playresy"), 1080)))
    orientation = "vertical" if H > W else "horizontal"
    avail = {k: v for k, v in profiles.items() if v.get("orientation") == orientation}
    if a.platform == "none":
        names = []
    elif a.platform == "all":
        names = list(avail)
    else:
        names = [n.strip() for n in a.platform.split(",") if n.strip()]
        bad = [n for n in names if n not in avail]
        if bad:
            print("error: unknown platform(s) %s for a %s canvas (available: %s)" % (bad, orientation, ", ".join(avail)), file=sys.stderr)
            return 1
    rects = {}
    for n in names:
        p = avail[n]
        sx, sy = W / float(p["base"][0]), H / float(p["base"][1])
        rects[n] = {k: int(round(p[k] * (sy if k in ("top", "bottom") else sx))) for k in ("top", "bottom", "left", "right")}

    rows, worst, checked_events = [], 0, 0
    for i, ev in enumerate(events):
        boxes = event_boxes(ev, styles, W, H)
        if boxes:
            checked_events += 1
        plain = re.sub(r"\{[^}]*\}", "", ev.get("text", "")).replace(r"\N", " ").strip()
        row = {"index": i + 1, "style": ev.get("style", ""), "start": ev.get("start", ""), "text": plain[:56], "overlaps": {}}
        for n in names:
            wpx, edges, area = 0, set(), 0
            for b in boxes:
                ov = overflow(b, rects[n], W, H)
                if ov["px"] > wpx:
                    wpx, edges, area = ov["px"], set(ov["edges"]), ov["area"]
                elif ov["px"] == wpx:
                    edges |= set(ov["edges"])
                    area = max(area, ov["area"])
            row["overlaps"][n] = {"px": wpx, "area": area, "edges": sorted(edges)}
            worst = max(worst, wpx)
        rows.append(row)

    hits = sum(1 for r in rows if any(v["px"] > 0 for v in r["overlaps"].values()))
    if not names:
        status, message = "not_checked", "no platform selected (--platform none)"
    elif checked_events == 0:
        status = "not_checked"
        message = ("no subtitle events found" if not rows else
                   "no checkable subtitle events found (Dialogue events have no text or drawing boxes)")
    elif hits:
        status, message = "fail", "%d event(s) outside the safe area (worst %d px)" % (hits, worst)
    else:
        status, message = "pass", "0 overlaps across %d platform(s)" % len(names)
    result = {"ass": a.ass_file, "canvas": [W, H], "platforms": names, "zones": rects,
              "events": len(rows), "events_checked": checked_events,
              "status": status, "checked": status != "not_checked", "message": message,
              "overlaps": hits, "worst_px": worst, "pass": status == "pass", "rows": rows}
    if a.json:
        print(json.dumps(result, indent=2))
    else:
        print("check_safe.py %s  ·  %s" % (VERSION, a.ass_file))
        print("canvas %dx%d (%s) · %d events · platforms: %s" % (W, H, orientation, len(rows), ", ".join(names) or "none"))
        if names:
            print("zones (px): " + " | ".join("%s T%d B%d L%d R%d" % (n, z["top"], z["bottom"], z["left"], z["right"]) for n, z in rects.items()))
            print("  #   style          text" + "".join("%9s" % n for n in names))
            for r in rows:
                cells = ""
                for n in names:
                    px = r["overlaps"].get(n, {}).get("px", 0)
                    cells += "%9s" % ("FAIL %d" % px if px else "ok")
                print("  %-3d %-14s %-36s%s" % (r["index"], r["style"][:14], r["text"][:36], cells))
                for n in names:
                    ov = r["overlaps"].get(n, {})
                    if ov.get("px", 0) > 0:
                        print("        ↳ %s: %d px outside (%s), ~%d px² covered" % (n, ov["px"], "/".join(ov["edges"]), ov["area"]))
        if status == "not_checked":
            print("NOT CHECKED — %s" % message)
        elif status == "pass":
            print("SAFE-PASS — 0 overlaps across %d platform(s)" % len(names))
        else:
            print("SAFE-FAIL — %d event(s) outside the safe area (worst %d px)" % (hits, worst))
    if status == "not_checked":
        return 2
    return 0 if status == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
