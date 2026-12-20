# Voiceover: fishing licenses (2.9.0)

Due 2026-12-22 12:00 -05:00, only once 2.9.0 is approved on both stores.

## Script (approved 2026-12-20)

The user recorded this themselves (the cloned voice was rejected).
`raw.m4a` holds three takes; take 1 (0.40-10.75 s) is used.

| Video time | Say |
|---|---|
| 0.5 - 3.2 s | Here's what's new in Anglers' Log version 2.9. |
| 3.7 - 6.6 s | Pro users can now store all their fishing licenses, |
| 7.6 - 11.4 s | and all users can attach tide details to their trips. Get started for free. |

## Build

- 13.2 s. Slides: 2.9.0 intro 0 s, licenses 3.2 s, tide 7 s, `end-card.png`
  10.2 s (0.5 s cross-fades). Silent base `licenses-silent.mp4`, in iCloud
  `projects/anglers-log/marketing/2026-12-22/`.
- `voiceover --take 0.40:10.75 --line 0:2.75@0.5 --line 2.95:6.05@3.7
  --line 6.35:10.35@7.6`, `background.mp3` `--music-start 0.45`.
- Captions: `captions-licenses.json`, burned in at `CAPTION_CENTER` 0.815
  (the default covers the chart). Final: `licenses-final.mp4`.
