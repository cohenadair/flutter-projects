# Voiceover: fishing licenses (2.9.0)

Due 2026-12-22 12:00 -05:00, only once 2.9.0 is approved on both stores.

## Script (approved 2026-12-20)

Voice generated with the `voiceover` skill (the user's cloned voice), one file
per line; line 2 (licenses) used the default seed.

**The user will record this themselves** (2026-12-20; the generated voice was
rejected). Line 1 (the jacket question) was cut, so the times and `--line`
settings below are from the generated take and get redone for the recording.

| Line | Video time | Say |
|---|---|---|
| 0 | 0.3 – 2.4 s | Here's what's new in Anglers' Log. |
| 2 | 6.95 – 10.35 s | Anglers' Log Pro keeps photos of the front and back. |
| 3 | 10.6 – 12.9 s | And your trips now have tide details. |
| 4 | 13.5 – 14.9 s | Get started for free. |

## Build

- 15.9 s. Slides: 2.9.0 intro 0 s, licenses 2.5 s, tide 10.3 s, `end-card.png`
  13.2 s (0.5 s cross-fades). Silent base `licenses-silent.mp4`, in iCloud
  `projects/anglers-log/marketing/2026-12-22/`.
- Lines joined with 0.5 s of silence into `enhanced.wav`;
  `--line 0:2.279@0.3 --line 2.579:6.819@2.7 --line 7.119:10.719@6.95
  --line 11.019:13.499@10.6 --line 13.799:15.388@13.5`, `background.mp3`
  `--music-start 0.45`.
- Captions: `captions-licenses.json`, burned in at `CAPTION_CENTER` 0.815
  (the default covers the chart). Final: `licenses-final.mp4`.
