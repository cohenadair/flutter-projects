# Voiceover script: "Bite" video

For `AnglersLog_AdB-Bite_NoCase_Universal_9x16.mp4` (18.6 s). **Approved by the
user on 2026-12-08.**

| Screen appears | On screen | Voiceover |
|---|---|---|
| 0 s | Catches per hour | I always wondered: when do the fish actually bite? |
| 3.5 s | Logging a catch | So now I log every catch. It only takes a few seconds. |
| 7.5 s | Catch details and weather | The bait, the spot, and the weather are all saved with it. |
| 11.5 s | Best hours and months | Then I can see my best hours and months, from my own catches. |
| 16 s | App logo | Free to start; no account needed. |

## Rebuild the video

Media is in iCloud Drive, `projects/anglers-log/marketing/2026-12-11/`.
`raw.m4a` was recorded on the iPhone mic with Voice Isolation, so it needed
no Adobe enhancement (`enhanced.wav` is a plain 48 kHz mono conversion). Takes 1 and 2
of 3 are used (lines 4 and 5 are from take 2: take 1 clipped the end of "catches", and its last line began with the leftover "s"). `bite-final.mp4` has captions (`captions-bite.json`). To rebuild,
run `social.py voiceover` into a temporary file, then `captions` on it.

- `--video` `AnglersLog_AdB-Bite_NoCase_Universal_9x16.mp4`
- `--voice enhanced.wav` (no `--take`; line times are in the recording)
- `--line 1.5:4.17@0.46 --line 4.17:7.08@3.57 --line 7.08:10.14@7.54`
  `--line 25.9:29.35@11.55 --line 29.5:31.7@15.45`
- `--music background.mp3 --music-start 0.45`
