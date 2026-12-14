#!/usr/bin/env python3
"""Generate cached section WAVs from a recap project manifest (stdlib only)."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave

if __package__:
    from .vietnamese import NORMALIZATION_VERSION, pronunciation
else:
    from vietnamese import NORMALIZATION_VERSION, pronunciation


class TtsError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, new_url):
        return None


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            name = stream.name
            stream.write(data)
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


def dotenv(path):
    """Parse literal key=value lines; never expand variables or execute content."""
    result = {}
    if path is None or not path.exists():
        return result
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('export '):
            line = line[7:].lstrip()
        key, sep, value = line.partition('=')
        key, value = key.strip(), value.strip()
        if not sep or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key):
            continue
        if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
            value = value[1:-1]
        else:
            value = re.split(r'\s+#', value, maxsplit=1)[0].rstrip()
        result[key] = value
    return result


def wav_duration(data, ffprobe):
    if len(data) < 44 or data[:4] != b'RIFF' or data[8:12] != b'WAVE':
        raise TtsError('Response/cache is not a RIFF WAV')
    try:
        with wave.open(io.BytesIO(data), 'rb') as stream:
            frames, channels, width = stream.getnframes(), stream.getnchannels(), stream.getsampwidth()
            samples = stream.readframes(frames)
            if frames <= 0 or stream.getframerate() <= 0 or len(samples) < frames * channels * width:
                raise TtsError('WAV has empty or truncated audio')
        with tempfile.TemporaryDirectory(prefix='recap-wav-') as folder:
            probe_path = Path(folder) / 'audio.wav'
            probe_path.write_bytes(data)
            proc = subprocess.run([ffprobe, '-v', 'error', '-show_entries', 'format=duration',
                                   '-of', 'json', str(probe_path)], capture_output=True, timeout=30)
        if proc.returncode:
            raise TtsError('ffprobe could not validate WAV')
        duration = float(json.loads(proc.stdout)['format']['duration'])
        if not 0 < duration < 86400:
            raise TtsError('Invalid WAV duration')
        return duration
    except (wave.Error, EOFError, ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
        raise TtsError('Could not validate WAV; check ffprobe and audio content') from exc


def request_wav(endpoint, key, payload):
    encoded = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    opener = urllib.request.build_opener(NoRedirect)
    for attempt in range(3):
        request = urllib.request.Request(endpoint, data=encoded, headers={
            'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json', 'Accept': 'audio/wav'})
        try:
            with opener.open(request, timeout=120) as response:
                data = response.read(64 * 1024 * 1024 + 1)
                if len(data) > 64 * 1024 * 1024:
                    raise TtsError('Audio response exceeds size limit')
                return data
        except urllib.error.HTTPError as exc:
            status = exc.code
            exc.close()
            if status in (401, 403):
                raise TtsError(f'TTS authorization denied (HTTP {status}); stopped') from None
            if (status == 429 or 500 <= status < 600) and attempt < 2:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise TtsError(f'TTS request failed (HTTP {status}); stopped') from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise TtsError('TTS connection failed; stopped') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('--ffprobe', default='ffprobe')
    parser.add_argument('--env-file', type=Path)
    parser.add_argument('--plan-only', action='store_true')
    args = parser.parse_args()
    manifest = args.project.resolve()
    root = manifest.parent
    project = json.loads(manifest.read_text(encoding='utf-8-sig'))
    config = project.get('tts', {})
    if not isinstance(config, dict) or set(config) - {'env_file', 'pause_ms', 'pronunciations'}:
        raise TtsError('tts supports only env_file, pause_ms and pronunciations; use private environment configuration')
    env_path = args.env_file if args.env_file is not None else config.get('env_file')
    if env_path is not None:
        env_path = Path(env_path)
        if not env_path.is_absolute():
            env_path = root / env_path
    file_env = dotenv(env_path)
    def setting(name):
        return os.environ[name] if name in os.environ else file_env.get(name, '')
    base, model, voice, key = (setting(name) for name in
                              ('TTS_BASE_URL', 'TTS_MODEL', 'TTS_VOICE', 'TTS_API_KEY'))
    configured = all(value.strip() for value in (base, model, voice))
    endpoint = base.rstrip('/') + '/audio/speech' if configured else ''
    if configured:
        parsed = urllib.parse.urlsplit(endpoint)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise TtsError('Invalid private TTS endpoint configuration')
    elif not args.plan_only:
        raise TtsError('Configure TTS_BASE_URL, TTS_MODEL and TTS_VOICE privately')
    pause = config.get('pause_ms', 250)
    if isinstance(pause, bool) or not isinstance(pause, (int, float)) or not 0 <= pause <= 60000:
        raise TtsError('pause_ms must be between 0 and 60000')
    sections = project.get('sections')
    if not isinstance(sections, list) or not sections:
        raise TtsError('sections must be a nonempty list')
    replacements = config.get('pronunciations', {})
    if not isinstance(replacements, dict):
        raise TtsError('pronunciations must be an object')
    work = root / 'work' / 'tts'
    plans, ids = [], set()
    for section in sections:
        sid, text = section.get('id'), section.get('text')
        if not isinstance(sid, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', sid) or sid in ids:
            raise TtsError('Section IDs must be unique safe letters/digits/underscores/hyphens')
        if not isinstance(text, str) or not text.strip():
            raise TtsError('Every section must have nonempty text')
        ids.add(sid)
        try:
            spoken = pronunciation(text, replacements)
        except ValueError as exc:
            raise TtsError(f'Section {sid}: {exc}') from None
        identity = json.dumps([endpoint, model, voice, spoken], ensure_ascii=False, separators=(',', ':'))
        digest = hashlib.sha256(identity.encode('utf-8')).hexdigest()
        plans.append((sid, text, spoken, work / (sid + '-' + digest + '.wav')))
    preview = [{'id': sid, 'text': text, 'spoken_text': spoken} for sid, text, spoken, _ in plans]
    atomic_write(work / 'preview.json', (json.dumps(preview, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    cache_count = 0
    durations = {}
    for sid, _, _, path in plans:
        if configured and path.is_file():
            try:
                durations[sid] = wav_duration(path.read_bytes(), args.ffprobe)
                cache_count += 1
            except TtsError:
                pass
    if args.plan_only:
        print(json.dumps({'sections': len(plans), 'space_word_estimate': sum(len(s[2].split()) for s in plans),
                          'valid_cache_count': cache_count}))
        return
    if cache_count < len(plans) and not key:
        raise TtsError('Configure TTS_API_KEY privately')
    rows = []
    for index, (sid, text, spoken, path) in enumerate(plans, 1):
        if sid not in durations:
            data = request_wav(endpoint, key, {'model': model, 'voice': voice, 'input': spoken, 'response_format': 'wav'})
            durations[sid] = wav_duration(data, args.ffprobe)
            atomic_write(path, data)
        rows.append({'id': sid, 'text': text, 'wav': path.relative_to(root).as_posix(),
                     'raw_duration': durations[sid], 'spoken_text': spoken})
        print(f'Section {index}/{len(plans)} ready', flush=True)
    result = {'normalization_version': NORMALIZATION_VERSION, 'pause_ms': pause,
              'pronunciations': dict(replacements), 'sections': rows,
              'raw_duration': sum(durations.values())}
    atomic_write(work / 'timing.json', (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print('TTS timing ready')


if __name__ == '__main__':
    try:
        main()
    except (TtsError, ValueError, OSError, TypeError, AttributeError):
        # Never include endpoint, response bodies, manifest prose, or credentials in errors.
        exc = sys.exc_info()[1]
        print(str(exc) if isinstance(exc, TtsError) else 'Invalid project or local file/tool error', file=sys.stderr)
        sys.exit(1)
