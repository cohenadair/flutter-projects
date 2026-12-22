#!/usr/bin/env python3
"""Builds a Tapd gameplay post: headline, framed gameplay with sound, end card.

Usage: tapd_gameplay_video.py <clip> <line 1> <line 2> <end_card.png> <out.mp4>

<clip> is a raw recording's stem, for example v01-colors. Needs Pillow and
ffmpeg. Audio is rebuilt from the clip's events by Tapd's build_video.py.
"""
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from release_video import CROSS, H, PAD, W, rounded

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tapd" / "screenshots" / "capture"))
import build_video as promo  # noqa: E402

RAW = promo.VIDEOS / "raw/screenshots/apple/iphone/en"
FADE = (1470, H - PAD)  # No bottom label, so the phone fades out at the padding.
PHONE_X, PHONE_Y, PHONE_W = 90, 464, 900
BEZEL = 14
END_SECONDS = 1.7


def overlay(lines, screen_h, path):
    """Everything drawn over the gameplay: background, phone edge, headline."""
    sw = PHONE_W - 2 * BEZEL
    x, y = PHONE_X + BEZEL, PHONE_Y + BEZEL
    im = Image.new("RGBA", (W, H), promo.BACKGROUND)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([PHONE_X, PHONE_Y, PHONE_X + PHONE_W, PHONE_Y + 2100],
                        radius=132, fill=(8, 8, 8), outline=(70, 70, 74), width=5)
    im.paste((0, 0, 0, 0), (x, y), rounded((sw, screen_h), 118))  # The screen.
    k = sw / 721
    d.rounded_rectangle([x + 248 * k, y + 25 * k, x + 473 * k, y + 91 * k],
                        radius=33 * k, fill="black")
    # Fade into the background.
    cover = Image.new("RGBA", (W, H), promo.BACKGROUND)
    alpha = Image.new("L", (1, H))
    for row in range(H):
        t = min(1, max(0, (row - FADE[0]) / (FADE[1] - FADE[0])))
        alpha.putpixel((0, row), round(255 * t * t * (3 - 2 * t)))  # Eased.
    im.paste(cover, (0, 0), alpha.resize((W, H)))

    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(
        "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf", 76)
    top = d.textbbox((540, 0), lines[0], font=font, anchor="ma")[1]
    for i, text in enumerate(lines):
        if d.textlength(text, font=font) > W - 80:
            sys.exit("Headline line too wide: %s" % text)
        d.text((540, PAD - top + i * 96), text, font=font, fill="white",
               anchor="ma")
    im.save(path)


def main():
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    stem, line1, line2, end_card, out = sys.argv[1:]
    video = RAW / (stem + ".mp4")
    events = json.loads((RAW / (stem + ".events.json")).read_text())
    lead = promo.VIDEO_LEAD["ios"]
    length = min(promo.duration(video) - lead - 0.3,
                 max(e["t"] for e in events) / 1000 + 0.8)
    sw = PHONE_W - 2 * BEZEL
    screen_h = round(sw * 2622 / 1206 / 2) * 2
    total = length - CROSS + END_SECONDS

    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        overlay([line1, line2], screen_h, tmp / "overlay.png")
        promo.build_audio(events, length, tmp / "audio.wav", tmp)
        promo.run([
            "ffmpeg", "-y", "-ss", "%.3f" % lead, "-t", "%.3f" % length,
            "-i", video, "-loop", "1", "-i", tmp / "overlay.png",
            "-loop", "1", "-t", str(END_SECONDS), "-i", end_card,
            "-i", tmp / "audio.wav", "-filter_complex",
            "color=c=black:s=%dx%d:r=60[bg];" % (W, H)
            + "[0:v]fps=60,scale=%d:%d[v];" % (sw, screen_h)
            + "[bg][v]overlay=%d:%d:shortest=1[a];"
            % (PHONE_X + BEZEL, PHONE_Y + BEZEL)
            + "[a][1:v]overlay=0:0:shortest=1,format=yuv420p,settb=AVTB[game];"
            + "[2:v]fps=60,scale=%d:%d,format=yuv420p,settb=AVTB[end];" % (W, H)
            + "[game][end]xfade=transition=fade:duration=%s:offset=%.3f[vout];"
            % (CROSS, length - CROSS)
            + "[3:a]afade=t=out:st=%.3f:d=%s,apad=whole_dur=%.3f,"
            "loudnorm=I=-14:TP=-1.5,aresample=48000[aout]"
            % (length - CROSS, CROSS, total),
            "-map", "[vout]", "-map", "[aout]", "-t", "%.3f" % total,
            "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", out])
    print("Wrote %s (%.1f s)" % (out, total))


if __name__ == "__main__":
    main()
