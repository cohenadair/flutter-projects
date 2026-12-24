#!/usr/bin/env python3
"""Builds a release post video: intro card, one slide per new feature, end card.

Also builds plain slide posts: leave out "version" for no intro card (then
"app", "icon" and its entry in "seconds" aren't needed either).

Usage: release_video.py <spec.json> <out.mp4>   (needs Pillow and ffmpeg)

Paths in the spec are relative to the spec file; "~" works. The stills are
saved beside <out.mp4>'s name as <out>-0.png, <out>-1.png, ...

{
  "app": "Anglers' Log", "version": "2.9.0", "background": "#07344e",
  "icon": "icon-1024.png", "end_card": "end-card.png",
  "decorations": [[150, 410, 170, 330]],   // optional: from x,y on the end card to x,y on the intro
  "features": [{"screenshot": "a.png", "headline": ["Line one,", "line two"],
                "label": "Available to Pro users"}],
  "accent": "#4caf50",                     // optional: label color
  "font": "/path/to/font.ttf",             // optional: replaces Helvetica Bold
  "seconds": [3.7, 4.3, 3.7, 3.0]          // intro, each feature, end card
}

"label" is optional; without it the phone fades out at the bottom padding.

Screenshots are 1320x2868-shaped iPhone captures (the island is drawn on).
"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
PAD = 230  # Clear space above the headline and below the label (platforms crop).
FADE = (1420, 1640)  # Where the phone fades out.
FADE_NO_LABEL = (1470, H - PAD)
CROSS = 0.5
ACCENT = (140, 205, 240)
FONT = ("/System/Library/Fonts/Helvetica.ttc", 1)  # Path and face index.


def font(size):
    return ImageFont.truetype(FONT[0], size, index=FONT[1])


def rounded(size, radius):
    mask = Image.new("L", (size[0] * 4, size[1] * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size[0] * 4 - 1, size[1] * 4 - 1], radius=radius * 4, fill=255)
    return mask.resize(size, Image.LANCZOS)


def intro(spec, load, card):
    im = Image.new("RGB", (W, H), spec["background"])
    d = ImageDraw.Draw(im)
    im.paste(load(spec["icon"]).resize((300, 300), Image.LANCZOS), (390, 470),
             rounded((300, 300), 66))
    for sx, sy, x, y in spec.get("decorations", []):
        piece = card.crop((sx - 46, sy - 46, sx + 46, sy + 46))
        im.paste(piece, (x - 46, y - 46), rounded((92, 92), 46))
    d.text((540, 850), spec["app"], font=font(64), fill=ACCENT, anchor="mm")
    d.text((540, 985), "New in", font=font(56), fill=(150, 172, 190), anchor="mm")
    d.text((540, 1135), "v" + spec["version"], font=font(208), fill="white", anchor="mm")
    return im


def feature(spec, item, load):
    px, py, pw = 90, 464, 900
    sw = pw - 28
    im = Image.new("RGB", (W, H), spec["background"])
    phone = im.copy()
    d = ImageDraw.Draw(phone)
    d.rounded_rectangle([px, py, px + pw, py + 1900], radius=132, fill=(8, 8, 8),
                        outline=(70, 70, 74), width=5)
    shot = load(item["screenshot"])
    shot = shot.resize((sw, round(shot.height * sw / shot.width)), Image.LANCZOS)
    phone.paste(shot, (px + 14, py + 14), rounded(shot.size, 118))
    k = sw / 721
    d.rounded_rectangle([px + 14 + 248 * k, py + 14 + 25 * k, px + 14 + 473 * k,
                         py + 14 + 91 * k], radius=33 * k, fill="black")
    label = item.get("label")
    fade = FADE if label else FADE_NO_LABEL
    alpha = Image.new("L", (1, H), 0)
    for y in range(H):
        t = min(1, max(0, (y - fade[0]) / (fade[1] - fade[0])))
        alpha.putpixel((0, y), round(255 * (1 - t * t * (3 - 2 * t))))  # Eased.
    im.paste(phone, (0, 0), alpha.resize((W, H)))

    d = ImageDraw.Draw(im)
    lines = item["headline"]
    top = d.textbbox((540, 0), lines[0], font=font(86), anchor="ma")[1]
    for i, text in enumerate(lines):
        if d.textlength(text, font=font(86)) > W - 80:
            sys.exit("Headline line too wide: %s" % text)
        d.text((540, PAD - top + i * 102), text, font=font(86), fill="white", anchor="ma")
    if label:
        bottom = d.textbbox((540, 0), label, font=font(48), anchor="ms")[3]
        d.text((540, H - PAD - bottom), label, font=font(48),
               fill=spec.get("accent", ACCENT), anchor="ms")
    return im


def main():
    global FONT
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    path, out = sys.argv[1], os.path.expanduser(sys.argv[2])
    with open(path) as f:
        spec = json.load(f)
    if "font" in spec:
        FONT = (os.path.expanduser(spec["font"]), 0)
    base = os.path.dirname(os.path.abspath(path))

    def load(name):
        return Image.open(os.path.join(base, os.path.expanduser(name))).convert("RGB")

    card = load(spec["end_card"])
    stills = [intro(spec, load, card)] if "version" in spec else []
    stills += [feature(spec, item, load) for item in spec["features"]]
    stills.append(card)
    seconds = spec["seconds"]
    if len(seconds) != len(stills):
        sys.exit("Give %d durations in \"seconds\"." % len(stills))

    command = ["ffmpeg", "-v", "error", "-y"]
    chain = []
    for n, (still, length) in enumerate(zip(stills, seconds)):
        name = "%s-%d.png" % (os.path.splitext(out)[0], n)
        still.save(name)
        # Each card but the last stays on for the cross-fade into the next.
        extra = CROSS if n < len(stills) - 1 else 0
        command += ["-loop", "1", "-framerate", "30", "-t", str(length + extra), "-i", name]
        chain.append("[%d]scale=%d:%d,setsar=1[s%d]" % (n, W, H, n))
    last, offset = "s0", 0.0
    for n in range(1, len(stills)):
        offset += seconds[n - 1]
        chain.append("[%s][s%d]xfade=transition=fade:duration=%s:offset=%.3f[x%d]"
                     % (last, n, CROSS, offset, n))
        last = "x%d" % n
    chain.append("[%s]format=yuv420p[v]" % last)
    subprocess.run(command + ["-filter_complex", ";".join(chain), "-map", "[v]",
                              "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.0",
                              "-crf", "18", "-movflags", "+faststart", out], check=True)
    print("Wrote %s (%.1f s)" % (out, sum(seconds)))


if __name__ == "__main__":
    main()
