#!/usr/bin/env python3
"""Watch a reference video WITH sound, free and local: download, transcribe, contact sheet, numbers, delete.

    python3 watchref.py <url>                         # -> refs/<date>-<uploader>-<id>/
    python3 watchref.py <url> --every 2 --out my-refs/one
    python3 watchref.py <url> --cookies-from-browser chrome   # posts that need a sign-in

Steps: yt-dlp downloads into a temp folder; mlx-whisper (large-v3-turbo) transcribes on your Mac; ffmpeg makes a
contact sheet (12 frames for videos under 48 s, else one every 4 s), counts hard cuts and measures loudness; the video
is deleted. Kept in the out folder: transcript.txt ([Ns] lines), sheet.jpg, numbers.json.

Music-only videos: whisper invents words over music, different on every run. Lines it rates as unlikely speech, that
run slower than talk or impossibly fast, or that repeat, are marked "doubtful" and not counted; if too few real words
remain for anyone to be talking, the video is reported as music only.

Nothing is sent anywhere except the download itself. Needs: yt-dlp, ffmpeg, and a Python with mlx-whisper
(Apple Silicon). If mlx-whisper lives in another venv, point WATCHREF_PY at that python."""
import argparse, datetime, json, math, os, re, shutil, subprocess, sys, tempfile

ROOT = os.getcwd()
VENV_PY = os.environ.get('WATCHREF_PY', sys.executable)
MODEL = 'mlx-community/whisper-large-v3-turbo'


def run(*a, **kw):
    p = subprocess.run(a, capture_output=True, text=True, **kw)
    if p.returncode: sys.exit(f'{a[0]} failed: {p.stderr[-800:]}')
    return p


def download(url, tmp, cookies):
    cmd = ['yt-dlp', '--no-playlist', '--no-progress', '-f', 'bv*[height<=1080]+ba/b', '--merge-output-format', 'mp4',
           '--write-info-json', '-o', os.path.join(tmp, 'v.%(ext)s'), url]
    if cookies: cmd[1:1] = ['--cookies-from-browser', cookies]
    p = subprocess.run(cmd, capture_output=True, text=True)
    vids = [f for f in os.listdir(tmp) if f.startswith('v.') and not f.endswith('.json')]
    if p.returncode or not vids:
        sys.exit('yt-dlp failed:\n' + (p.stderr or p.stdout)[-1500:])
    info = json.load(open(os.path.join(tmp, 'v.info.json')))
    return os.path.join(tmp, vids[0]), info


def probe(path):
    j = json.loads(run('ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', path).stdout)
    v = next((s for s in j['streams'] if s['codec_type'] == 'video'), {})
    a = any(s['codec_type'] == 'audio' for s in j['streams'])
    num, den = (v.get('avg_frame_rate') or '0/1').split('/')
    return {'duration_s': round(float(j['format']['duration']), 2), 'width': v.get('width'), 'height': v.get('height'),
            'fps': round(int(num) / int(den), 2) if int(den) else None, 'has_audio': a}


TRANSCRIBE = r'''
import json, sys, mlx_whisper
r = mlx_whisper.transcribe(sys.argv[1], path_or_hf_repo=sys.argv[2], word_timestamps=True)
segs = [{"start": s["start"], "end": s["end"], "text": s["text"].strip(),
         "words": len(s.get("words") or s["text"].split()),
         "no_speech": round(s.get("no_speech_prob", 0), 2), "logprob": round(s.get("avg_logprob", 0), 2)} for s in r["segments"]]
json.dump({"language": r.get("language"), "segments": segs}, open(sys.argv[3], "w"))
'''


def transcribe(path, tmp):
    if not os.path.exists(VENV_PY):
        sys.exit(f'python not found: {VENV_PY} (set WATCHREF_PY to a python with mlx-whisper)')
    wav, out = os.path.join(tmp, 'a.wav'), os.path.join(tmp, 't.json')
    run('ffmpeg', '-v', 'error', '-y', '-i', path, '-vn', '-ac', '1', '-ar', '16000', wav)
    run(VENV_PY, '-I', '-c', TRANSCRIBE, wav, MODEL, out, env=os.environ.copy())
    return json.load(open(out))


def contact_sheet(path, dur, every, dst):
    n = max(1, math.ceil(dur / every)); cols = min(6, n); rows = math.ceil(n / cols)
    # This ffmpeg has no drawtext (and there is no Pillow), so frames carry no label: read left to right, top to
    # bottom; frame k (from 0) is at k * every seconds. numbers.json lists the times.
    vf = f"fps=1/{every}:start_time=0,scale=320:-2,tile={cols}x{rows}:padding=4:color=black"
    run('ffmpeg', '-v', 'error', '-y', '-i', path, '-vf', vf, '-frames:v', '1', '-q:v', '3', dst)
    return n


def cuts(path):
    p = subprocess.run(['ffmpeg', '-v', 'info', '-i', path, '-vf', "select='gt(scene,0.3)',showinfo", '-an', '-f', 'null', '-'],
                       capture_output=True, text=True)
    return [round(float(m), 2) for m in re.findall(r'pts_time:([\d.]+)', p.stderr)]


def loudness(path):
    p = subprocess.run(['ffmpeg', '-v', 'info', '-i', path, '-vn', '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True)
    i = re.findall(r'I:\s+(-?[\d.]+) LUFS', p.stderr); lra = re.findall(r'LRA:\s+([\d.]+) LU', p.stderr)
    return (float(i[-1]) if i else None), (float(lra[-1]) if lra else None)


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', (s or 'video').lower()).strip('-')[:40]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('url')
    ap.add_argument('--every', type=float, help='seconds between contact-sheet frames (default: 4, or 12 frames for videos under 48 s)')
    ap.add_argument('--out', help='folder for transcript.txt, sheet.jpg, numbers.json (default refs/...)')
    ap.add_argument('--cookies-from-browser', dest='cookies', help='e.g. chrome, for posts that need a sign-in')
    a = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix='watchref-')
    try:
        video, info = download(a.url, tmp, a.cookies)
        who = info.get('channel') or info.get('uploader') or info.get('uploader_id') or 'unknown'
        out = a.out or os.path.join(ROOT, 'refs', f"{datetime.date.today():%Y-%m-%d}-{slug(who)}-{slug(info.get('id'))}")
        os.makedirs(out, exist_ok=True)

        meta = probe(video)
        t = transcribe(video, tmp) if meta['has_audio'] else {'language': None, 'segments': []}
        # 3 Dec 2026: a 6 s Short got 2 frames at the old fixed 4 s, so short videos now get 12 frames
        every = a.every or (4 if meta['duration_s'] >= 48 else max(0.25, round(meta['duration_s'] / 12, 2)))
        frames = contact_sheet(video, meta['duration_s'], every, os.path.join(out, 'sheet.jpg'))
        cut_times = cuts(video)
        lufs, lra = loudness(video) if meta['has_audio'] else (None, None)

        dur = meta['duration_s']
        # 3 Dec 2026: on music-only Shorts whisper invented words ("forthright", "love"). A segment whisper itself rates
        # as probably not speech, reads with low confidence, runs far slower than talk (under 0.8 words a second; speech is
        # 2 to 3) or impossibly fast (over 6 a second: whisper's stock "Thank you." squeezed into a blip), or repeats the same line 3+ times (a looped lyric) is kept in the transcript but marked and not counted.
        # Whisper invents different words on each run of the same music, so its own scores alone were not enough.
        t['segments'] = [s for s in t['segments'] if any(c.isalpha() for c in s['text'])]
        seen = {}
        for s in t['segments']:
            seen[s['text'].lower()] = seen.get(s['text'].lower(), 0) + 1
        for s in t['segments']:
            span = max(0.1, s['end'] - s['start'])
            s['music'] = (s.get('no_speech', 0) > 0.5 or s.get('logprob', 0) < -1.0 or s['words'] / span < 0.8 or s['words'] / span > 6
                          or seen[s['text'].lower()] >= 3)
        segs = [s for s in t['segments'] if not s['music']]
        # whole-video check: a talking video runs about 3 words a second; under 0.5 counted words a second of video
        # means what is left is still whisper inventing words over music, so nothing is counted
        if t['segments'] and sum(s['words'] for s in segs) < 0.5 * dur:
            for s in t['segments']: s['music'] = True
            segs = []
        # no counted speech in a video that has sound (including an empty transcript) = no voice, music or silence only
        music_only = bool(meta['has_audio']) and not segs
        words = sum(s['words'] for s in segs)
        speech = sum(s['end'] - s['start'] for s in segs)
        first = segs[0]['text'] if segs else ''
        nums = {
            'url': a.url, 'watched': f'{datetime.date.today():%d %b %Y}', 'uploader': who,
            'title': info.get('title') or info.get('description', '')[:120],
            'upload_date': info.get('upload_date'),
            'views': info.get('view_count'), 'likes': info.get('like_count'), 'comments': info.get('comment_count'),
            **meta, 'language': t['language'],
            'words': words, 'words_per_min': round(words / speech * 60) if speech else None,
            'speech_share': round(speech / dur, 2) if dur else None,
            'first_line': first, 'first_words_at_s': round(segs[0]['start'], 2) if segs else None,
            'hard_cuts': len(cut_times), 'cuts_per_10s': round(len(cut_times) / dur * 10, 2) if dur else None,
            'cut_times_s': cut_times, 'loudness_lufs': lufs, 'loudness_range_lu': lra,
            'music_only': music_only, 'doubtful_lines': sum(1 for s in t['segments'] if s['music']),
            'sheet_frames': frames, 'sheet_every_s': every,
            'sheet_times_s': [round(k * every, 2) for k in range(frames)],
        }
        lines = [f"{a.url}  (watched with sound via watchref.py: mlx-whisper large-v3-turbo, local, {nums['watched']})",
                 f"lang={t['language']}" + ("  (no speech found: music only)" if music_only else "")] + [
                 f"[{int(s['start'])}s] {s['text']}" + ("   (doubtful: probably music, not counted)" if s['music'] else "") for s in t['segments']]
        open(os.path.join(out, 'transcript.txt'), 'w').write('\n'.join(lines) + '\n')
        json.dump(nums, open(os.path.join(out, 'numbers.json'), 'w'), indent=1, ensure_ascii=False)

        print('\n'.join(lines)); print()
        for k in ('uploader', 'title', 'upload_date', 'views', 'likes', 'comments', 'duration_s', 'width', 'height', 'fps',
                  'language', 'music_only', 'doubtful_lines', 'words_per_min', 'speech_share', 'first_words_at_s', 'hard_cuts', 'cuts_per_10s',
                  'loudness_lufs', 'loudness_range_lu'):
            print(f'{k:>18}: {nums[k]}')
        print(f"\nsaved {os.path.relpath(out, ROOT)}/ (transcript.txt, sheet.jpg {frames} frames, numbers.json); video deleted")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
