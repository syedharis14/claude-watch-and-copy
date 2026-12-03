# claude-watch-and-copy

Let Claude Code **watch a video with sound**, measure it, write a style sheet, and rebuild your own video in that style. Two small, free tools and a Claude Code skill. Everything runs on your own machine.

From the Agentwright video "Claude Code Can Now Watch a Video and Copy Its Style".

## watchref.py: watch any video with sound

```bash
python3 watchref.py https://youtube.com/shorts/<id>
```

It downloads the video (yt-dlp), transcribes it locally (mlx-whisper large-v3-turbo), makes a contact sheet, counts hard cuts, measures loudness, saves `transcript.txt`, `sheet.jpg` and `numbers.json` to `refs/…`, and deletes the video.

Two things it learned the hard way:
- **Short videos get 12 frames.** One frame every 4 seconds gave a 6-second Short two pictures.
- **Music is not speech.** Whisper invents words over music ("forthright", "love", "Thank you."), different on every run. Lines that look invented are marked doubtful and not counted, and a video with too few real words is reported as `music_only`.

Needs: `yt-dlp`, `ffmpeg`, and a Python with `mlx-whisper` (Apple Silicon). If mlx-whisper is in another venv: `WATCHREF_PY=/path/to/venv/bin/python python3 watchref.py <url>`.

## recordhtml.mjs: record an HTML animation, frame by frame

```bash
npm install
node recordhtml.mjs page.html out.mp4 --seconds 6 --fps 30 --size 720x720
```

The page runs on a virtual clock (requestAnimationFrame, performance.now, Date.now, timers), moved forward exactly 1/30 s per frame, and each frame is captured by headless Chrome. No dropped or doubled frames, however slow the machine. Page errors are printed; `--no-shim` runs in real time to tell a page crash from a clock problem.

Needs: Node 18+, `ffmpeg`, and `@remotion/renderer` (installed by `npm install`; it brings its own headless Chrome).

## The skill

Copy `.claude/skills/copy-style/` into your project's `.claude/skills/`. Ask Claude Code to "copy the style of <url>" and it will watch, write a style sheet, and build.

## Example

`examples/rocket/` has the prompt and the HTML files four Claude models wrote for it, one try each, no edits (Opus's first answer crashes on `Array.from`'s map getting no third argument; `claude-opus-5-5-fix.html` is its second try). `examples/style-sheet.md` is the sheet written after watching three Shorts.

Keep the format, change the content: don't reuse anyone's footage, music or words.

## License

MIT
