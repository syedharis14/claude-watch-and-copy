---
name: copy-style
description: Watch one to three reference videos with sound, write a measured style sheet, and build a new video in that style. Use when asked to copy, match or learn the style of a video, Short or reel.
---

# Copy a video's style

1. **Watch each reference** with `python3 watchref.py <url>` (add `--cookies-from-browser chrome` for posts that need a sign-in). Read its `numbers.json`, `transcript.txt` and `sheet.jpg`. If it says `music_only: true`, there is no voice: don't trust any words in the transcript.
2. **Write a style sheet** (see `examples/style-sheet.md`) from what was measured, not from memory: length and loop, hard cuts per 10 s, voice or music only, loudness, background, where text sits and how big it is, the layout, the call to action at the end, the title pattern. Two or three references from one creator give a steadier sheet than one.
3. **Keep the format, change the content.** Write your own prompt or script; never reuse the reference's footage, music or words.
4. **Build** from the style sheet, then check the result against it line by line.
5. **Record HTML animations** with `node recordhtml.mjs page.html out.mp4 --seconds 6`. If a recording is black, read the page errors it prints; run with `--no-shim` to see whether the page itself crashes.
6. **Show what broke.** Keep the failures (a crash, a refusal, a wrong first read) and the fix next to the result.
