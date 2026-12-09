# Voiceover script: "Spot" video

For `AnglersLog_AdA-Spot_NoCase_Universal_9x16.mp4` (17 s). Approved by the
user on 2026-12-08.

| Heard at | On screen | Voiceover |
|---|---|---|
| 0.70 s | Map of fishing spots | I used to find a great spot, then forget where it was. |
| 3.55 s | Logging a catch | So I built Anglers' Log. Add a photo, pick the species, and you're done. |
| 7.75 s | Catch details and weather | It saves everything you need - the bait, the spot, even the weather. |
| 11.90 s | Choosing what to track | Track only what matters to you. |
| 14.35 s | App logo | Free to start; no account needed. |

## Rebuild the video

Media is in iCloud Drive, `projects/anglers-log/marketing/2026-12-09/`.
`spot-final.mp4` there has captions (`captions-spot.json`); the uncaptioned
step isn't kept. To rebuild, run `social.py voiceover`
with the arguments below into a temporary file, then `captions` on that file.

- `--video` `AnglersLog_AdA-Spot_NoCase_Universal_9x16.mp4`
- `--voice enhanced.wav` (a plain 48 kHz mono conversion of the iPhone Voice
  Isolation recording, re-recorded 2026-12-09; take 1 of 3; no `--take`)
- `--line 1.28:4.02@0.70 --line 4.10:8.06@3.55 --line 8.07:11.52@7.75`
  `--line 11.54:13.17@11.90+2 --line 13.28:15.6@14.35`
- `--music background.mp3 --music-start 0.45`
