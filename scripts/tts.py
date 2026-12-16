#!/usr/bin/env python3
"""Generate cached section WAVs from a recap project manifest and a configured TTS server.

Supports any OpenAI-compatible /audio/speech server, servers that return MP3/OGG/other
audio (converted to PCM WAV with ffmpeg), optional voice, header auth, DNS override,
base64/url JSON responses, and async job APIs through a private JSON config
(TTS_CONFIG). See references/tts.md for the config format. Only stdlib is needed here.

Quick test of a server:
    python tts.py --env-file .env.tts --check --text "Xin chào, đây là giọng đọc thử."
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import socket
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

CACHE_SCHEMA = 3
MAX_AUDIO_BYTES = 64 * 1024 * 1024
MAX_JSON_BYTES = 4 * 1024 * 1024
_DROP = object()


class TtsError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, new_url):
        return None  # do not forward credentials to another host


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
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
            value = value[1:-1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].rstrip()
        result[key] = value
    return result


def _parse_resolve(value: str) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for item in re.split(r"[,;\s]+", value.strip()):
        if not item:
            continue
        if "=" in item:
            host, ip = item.split("=", 1)
        elif ":" in item:
            host, ip = item.rsplit(":", 1)
        else:
            raise TtsError("TTS_RESOLVE entries must look like host=ip,host2=ip2")
        host, ip = host.strip().lower(), ip.strip()
        if not host or not ip:
            raise TtsError("Invalid TTS_RESOLVE entry")
        mapping[host] = ip
    return mapping


def install_resolver(mapping: dict[str, str]) -> None:
    """Resolve selected hosts to explicit IPs while keeping TLS SNI/certificate checks."""
    if not mapping:
        return
    original = socket.getaddrinfo

    def patched(host, port, *args, **kwargs):
        target = mapping.get(str(host).lower()) if isinstance(host, str) else None
        return original(target or host, port, *args, **kwargs)

    socket.getaddrinfo = patched


def _render_template(value, values: dict):
    if isinstance(value, str):
        exact = re.fullmatch(r"\{([a-z_]+)\}", value)
        if exact and exact.group(1) in values:
            replacement = values[exact.group(1)]
            return _DROP if replacement == "" else replacement
        def repl(match):
            key = match.group(1)
            return str(values.get(key, match.group(0)))
        return re.sub(r"\{([a-z_]+)\}", repl, value)
    if isinstance(value, list):
        items = []
        for item in value:
            rendered = _render_template(item, values)
            if rendered is not _DROP:
                items.append(rendered)
        return items
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            rendered = _render_template(item, values)
            if rendered is not _DROP:
                result[key] = rendered
        return result
    return value


def _dig(obj, path: str | None):
    if not path:
        return obj
    current = obj
    for part in str(path).split("."):
        if part == "":
            continue
        match = re.fullmatch(r"([^\[]+)\[(\d+)\]", part)
        if match:
            key, idx = match.group(1), int(match.group(2))
            if isinstance(current, dict):
                current = current[key]
            else:
                raise KeyError(key)
            current = current[idx]
        elif isinstance(current, list):
            current = current[int(part)]
        else:
            current = current[part]
    return current


def _is_riff_wav(data: bytes) -> bool:
    return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"


def _wav_info(data: bytes, ffprobe: str) -> float:
    if len(data) < 44 or not _is_riff_wav(data):
        raise TtsError("Response/cache is not a RIFF WAV")
    try:
        with wave.open(io.BytesIO(data), "rb") as stream:
            frames, channels, width = stream.getnframes(), stream.getnchannels(), stream.getsampwidth()
            samples = stream.readframes(frames)
            rate = stream.getframerate()
            if frames <= 0 or rate <= 0 or len(samples) < frames * channels * width:
                raise TtsError("WAV has empty or truncated audio")
        with tempfile.TemporaryDirectory(prefix="recap-wav-") as folder:
            probe_path = Path(folder) / "audio.wav"
            probe_path.write_bytes(data)
            proc = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration",
                                   "-of", "json", str(probe_path)], capture_output=True, timeout=30)
        if proc.returncode:
            raise TtsError("ffprobe could not validate WAV")
        duration = float(json.loads(proc.stdout)["format"]["duration"])
        if not 0 < duration < 86400:
            raise TtsError("Invalid WAV duration")
        return duration
    except (wave.Error, EOFError, ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
        raise TtsError("Could not validate WAV; check ffprobe and audio content") from exc


class Provider:
    """Request builder for sync/async/custom TTS HTTP APIs."""

    def __init__(self, setting, root: Path, ffmpeg: str, ffprobe: str):
        self.ffmpeg, self.ffprobe = ffmpeg, ffprobe
        self.root = root
        config_path = setting("TTS_CONFIG")
        cfg: dict = {}
        self.config_path = None
        if config_path:
            path = Path(config_path).expanduser()
            if not path.is_absolute():
                path = root / path
            self.config_path = path.resolve()
            try:
                cfg = json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, json.JSONDecodeError) as exc:
                raise TtsError("Could not read TTS_CONFIG JSON") from exc
            if not isinstance(cfg, dict):
                raise TtsError("TTS_CONFIG must contain a JSON object")
        self.cfg = cfg
        self.source = "config" if cfg else "env"
        self.api_key = setting("TTS_API_KEY") or cfg.get("api_key", "")
        self.model = setting("TTS_MODEL") or cfg.get("model", "")
        self.voice = setting("TTS_VOICE") or cfg.get("voice", "")
        self.lang = setting("TTS_LANGUAGE") or cfg.get("language", "")
        self.response_format = setting("TTS_RESPONSE_FORMAT") or cfg.get("response_format", "wav")
        self.timeout = float(setting("TTS_TIMEOUT") or cfg.get("timeout", 180))
        if not math.isfinite(self.timeout) or not 1 <= self.timeout <= 1800:
            raise TtsError("TTS timeout must be between 1 and 1800 seconds")
        base_url = (setting("TTS_BASE_URL") or cfg.get("base_url") or "").strip()
        explicit_url = (setting("TTS_SPEECH_URL") or cfg.get("url") or "").strip()
        if explicit_url:
            url = explicit_url
        elif base_url:
            if base_url.rstrip("/").endswith("/audio/speech") and not cfg:
                url = base_url.rstrip("/")
            else:
                path = setting("TTS_SPEECH_PATH") or cfg.get("path") or "/audio/speech"
                url = base_url.rstrip("/") + "/" + str(path).lstrip("/")
        else:
            url = ""
        self.url = url
        self.method = str(cfg.get("method", "POST")).upper()
        if self.method not in ("POST", "GET"):
            raise TtsError("TTS method must be POST or GET")
        self.headers_cfg = cfg.get("headers")
        self.auth_cfg = cfg.get("auth") or {"type": "bearer"}
        self.query_cfg = cfg.get("query") or {}
        self.payload_cfg = cfg.get("payload")
        self.response_cfg = cfg.get("response", {"type": "audio"})
        if not isinstance(self.response_cfg, dict) or self.response_cfg.get("type", "audio") not in ("audio", "base64", "url"):
            raise TtsError("TTS response.type must be audio, base64 or url")
        self.async_cfg = cfg.get("async")
        self.transcode = bool(cfg.get("transcode", True))
        self.resolve = dict(cfg.get("resolve") or {})
        self.resolve.update(_parse_resolve(setting("TTS_RESOLVE")))
        if self.resolve:
            install_resolver(self.resolve)
        if self.url:
            parsed = urllib.parse.urlsplit(self.url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.username or parsed.password \
                    or parsed.fragment:
                raise TtsError("Invalid TTS endpoint URL (credentials/fragments are not allowed; use env/config)")
        self._values_base = {
            "api_key": self.api_key, "model": self.model, "voice": self.voice, "lang": self.lang,
            "response_format": self.response_format,
        }

    @property
    def configured(self) -> bool:
        return bool(self.url)

    def _values(self, text: str | None, redact: bool = False) -> dict:
        values = dict(self._values_base)
        values["text"] = "{text}" if text is None else text
        if redact:
            values["api_key"] = "<api_key>"
        return values

    def _default_payload(self, values: dict) -> dict:
        payload = {"model": values["model"], "input": values["text"], "response_format": values["response_format"]}
        if values["voice"]:
            payload["voice"] = values["voice"]
        if values["lang"]:
            payload["language"] = values["lang"]
        return payload

    def payload_for(self, text: str) -> dict:
        values = self._values(text)
        template = self.payload_cfg if self.payload_cfg is not None else self._default_payload(values)
        rendered = _render_template(template, values)
        if not isinstance(rendered, dict):
            raise TtsError("Rendered TTS payload is not a JSON object")
        return rendered

    def headers_for(self, redact: bool = False) -> dict:
        values = self._values(None, redact=redact)
        if self.headers_cfg is not None:
            headers = _render_template(self.headers_cfg, values)
            if not isinstance(headers, dict):
                raise TtsError("TTS headers must be a JSON object")
            headers.setdefault("Content-Type", "application/json")
            return {str(k): str(v) for k, v in headers.items()}
        headers = {
            "Content-Type": "application/json",
            "Accept": "audio/*, application/json;q=0.9, */*;q=0.8",
            "User-Agent": "video-agent-recap/3.0",
        }
        auth = self.auth_cfg if isinstance(self.auth_cfg, dict) else {"type": "bearer"}
        kind = str(auth.get("type", "bearer")).lower()
        if kind == "bearer" and self.api_key:
            headers["Authorization"] = "Bearer " + ("<api_key>" if redact else self.api_key)
        elif kind == "header" and self.api_key:
            name = auth.get("name", "X-API-Key")
            prefix = auth.get("prefix", "")
            headers[str(name)] = prefix + ("<api_key>" if redact else self.api_key)
        return headers

    def query_for(self, text: str, redact: bool = False) -> dict:
        if not self.query_cfg:
            return {}
        values = self._values(text, redact=redact)
        auth = self.auth_cfg if isinstance(self.auth_cfg, dict) else {}
        if str(auth.get("type", "")).lower() == "query" and self.api_key:
            values = dict(values)
            values["api_key"] = "<api_key>" if redact else self.api_key
            key_name = auth.get("name")
            rendered = _render_template(self.query_cfg, values)
            if key_name:
                rendered[str(key_name)] = values["api_key"]
            return {str(k): str(v) for k, v in rendered.items()}
        rendered = _render_template(self.query_cfg, values)
        return {str(k): str(v) for k, v in rendered.items()} if isinstance(rendered, dict) else {}

    def _with_query(self, url: str, query: dict) -> str:
        if not query:
            return url
        parts = urllib.parse.urlsplit(url)
        existing = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        merged = existing + [(k, v) for k, v in query.items() if k not in {x for x, _ in existing}]
        return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(merged), parts.fragment))

    def describe(self) -> dict:
        """Stable, secret-free description used in the WAV cache key."""
        values = self._values(None, redact=True)
        template = self.payload_cfg if self.payload_cfg is not None else self._default_payload(values)
        payload = _render_template(template, values)
        return {
            "schema": CACHE_SCHEMA,
            "url": self.url, "method": self.method,
            "headers": self.headers_for(redact=True), "query": self.query_for("{text}", redact=True),
            "payload": payload,
            "response": self.response_cfg, "async": self.async_cfg,
            "transcode": self.transcode, "wav_rate": 44100,
        }

    def _open(self, request: urllib.request.Request, timeout: float | None = None, max_bytes: int = MAX_AUDIO_BYTES):
        opener = urllib.request.build_opener(NoRedirect)
        for attempt in range(3):
            try:
                with opener.open(request, timeout=timeout or self.timeout) as response:
                    data = response.read(max_bytes + 1)
                    if len(data) > max_bytes:
                        raise TtsError("TTS response exceeds size limit")
                    return data, response.headers.get("Content-Type", "")
            except urllib.error.HTTPError as exc:
                status = exc.code
                try:
                    detail = exc.read(300).decode("utf-8", "replace")
                except OSError:
                    detail = ""
                exc.close()
                if status in (401, 403):
                    raise TtsError(f"TTS authorization denied (HTTP {status}); stopped") from None
                if status in (429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(0.8 * (attempt + 1))
                    continue
                raise TtsError(f"TTS request failed (HTTP {status}); stopped{': ' + detail[:160] if detail else ''}") from None
            except (urllib.error.URLError, TimeoutError, OSError):
                if attempt < 2:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise TtsError("TTS connection failed; stopped") from None
        raise TtsError("TTS request failed")

    def _json(self, data: bytes) -> dict:
        try:
            obj = json.loads(data.decode("utf-8", "replace"))
        except json.JSONDecodeError as exc:
            raise TtsError("TTS server returned invalid JSON") from exc
        if not isinstance(obj, (dict, list)):
            raise TtsError("TTS server returned unexpected JSON")
        return obj

    def _audio_from_json(self, obj, response_cfg: dict, headers: dict) -> bytes:
        kind = response_cfg.get("type", "audio")
        if kind == "base64":
            try:
                value = _dig(obj, response_cfg.get("path", "audio"))
            except (KeyError, IndexError, TypeError, ValueError):
                raise TtsError("TTS JSON response is missing the base64 audio field") from None
            if isinstance(value, dict):
                value = value.get("audio") or value.get("data") or value.get("base64")
            if not isinstance(value, str) or not value.strip():
                raise TtsError("TTS JSON response contains no base64 audio")
            value = re.sub(r"^data:[^;]+;base64,", "", value.strip())
            try:
                data = base64.b64decode(value, validate=False)
            except (ValueError, TypeError) as exc:
                raise TtsError("TTS server returned invalid base64 audio") from exc
            return data
        if kind == "url":
            try:
                url = _dig(obj, response_cfg.get("path", "url"))
            except (KeyError, IndexError, TypeError, ValueError):
                raise TtsError("TTS JSON response is missing the audio URL field") from None
            if not isinstance(url, str) or not url:
                raise TtsError("TTS JSON response contains no audio URL")
            url = urllib.parse.urljoin(self.url, url)
            request = urllib.request.Request(url, headers={"User-Agent": "video-agent-recap/3.0"})
            data, _ = self._open(request)
            return data
        raise TtsError("Unknown TTS response type")

    def _request_sync(self, text: str) -> bytes:
        values = self._values(text)
        payload = self.payload_for(text)
        headers = self.headers_for()
        query = self.query_for(text)
        url = self._with_query(self.url, query)
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if self.method != "GET" else None
        request = urllib.request.Request(url, data=data, headers=headers, method=self.method)
        raw, content_type = self._open(request)
        if self.response_cfg.get("type", "audio") == "audio":
            stripped = raw.lstrip()
            # Some servers return JSON even for an "audio" endpoint.
            if stripped[:1] == b"{":
                obj = self._json(raw)
                auto = _auto_extract_json(obj, self, headers)
                if auto is not None:
                    return auto
                message = obj.get("error", obj) if isinstance(obj, dict) else obj
                raise TtsError("TTS server returned JSON instead of audio: " + str(message)[:160])
            return raw
        if self.response_cfg.get("type") == "base64" and raw[:4] == b"RIFF":
            return raw
        return self._audio_from_json(self._json(raw), self.response_cfg, headers)

    def _async_call(self, text: str) -> bytes:
        cfg = self.async_cfg
        if not isinstance(cfg, dict):
            raise TtsError("TTS async config must be an object")
        # 1. create job using the normal payload
        values = self._values(text)
        payload = self.payload_for(text)
        headers = self.headers_for()
        query = self.query_for(text)
        url = self._with_query(self.url, query)
        request = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=headers)
        raw, _ = self._open(request)
        created = self._json(raw)
        try:
            job_id = str(_dig(created, cfg.get("job_id_path", "job_id")))
        except (KeyError, IndexError, TypeError, ValueError):
            raise TtsError("TTS async response has no job id") from None
        if not job_id or job_id == "None":
            raise TtsError("TTS async response has empty job id")
        job_values = dict(self._values(text))
        job_values["job_id"] = job_id
        status_url_template = cfg.get("status_url", "{base_url}/api/tts/jobs/{job_id}")
        audio_url_template = cfg.get("audio_url", "{base_url}/api/tts/jobs/{job_id}/audio")
        base_url = self.cfg.get("base_url") or (self.url.rsplit("/", 1)[0] if "/" in self.url else self.url)
        job_values["base_url"] = base_url.rstrip("/")
        status_url = _render_template(status_url_template, job_values)
        audio_url = _render_template(audio_url_template, job_values)
        status_url = urllib.parse.urljoin(self.url, str(status_url))
        audio_url = urllib.parse.urljoin(self.url, str(audio_url))
        interval = float(cfg.get("interval", 2)); timeout = float(cfg.get("timeout", 300))
        if not math.isfinite(interval) or interval <= 0 or not math.isfinite(timeout) or timeout <= 0:
            raise TtsError("Invalid async interval/timeout")
        done = {str(x).lower() for x in cfg.get("done", ["completed", "complete", "done", "success", "succeeded", "finished"])}
        failed = {str(x).lower() for x in cfg.get("failed", ["failed", "error", "cancelled", "canceled"])}
        status_path = cfg.get("status_path", "status")
        deadline = time.monotonic() + timeout
        # Reuse configured/custom auth headers for polling and audio download.
        poll_headers = dict(self.headers_for())
        poll_headers.pop("Content-Type", None)
        poll_headers["Accept"] = "application/json, audio/*;q=0.9, */*;q=0.8"
        while time.monotonic() < deadline:
            status_req = urllib.request.Request(status_url, headers=poll_headers)
            raw, _ = self._open(status_req, max_bytes=MAX_JSON_BYTES)
            try:
                state = str(_dig(self._json(raw), status_path)).lower()
            except (KeyError, IndexError, TypeError, ValueError):
                state = ""
            if state in done:
                break
            if state in failed:
                raise TtsError("TTS async job failed")
            time.sleep(interval)
        else:
            raise TtsError("TTS async job timed out")
        audio_req = urllib.request.Request(audio_url, headers=poll_headers)
        data, _ = self._open(audio_req)
        if data.lstrip()[:1] == b"{":
            obj = self._json(data)
            auto = _auto_extract_json(obj, self, headers)
            if auto is not None:
                return auto
            raise TtsError("TTS async audio endpoint returned JSON instead of audio")
        return data

    def request_audio(self, text: str) -> bytes:
        return self._async_call(text) if self.async_cfg else self._request_sync(text)

    def to_wav(self, data: bytes) -> tuple[bytes, bool]:
        """Return (RIFF WAV, converted). Non-WAV audio is converted to mono 44.1 kHz PCM16."""
        if _is_riff_wav(data):
            return data, False
        if not self.transcode:
            raise TtsError("TTS server did not return WAV and transcode is disabled")
        if not data:
            raise TtsError("TTS server returned empty audio")
        with tempfile.TemporaryDirectory(prefix="tts-convert-") as folder:
            src = Path(folder) / "input.bin"
            dst = Path(folder) / "output.wav"
            src.write_bytes(data)
            proc = subprocess.run([self.ffmpeg, "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1",
                                   "-ar", "44100", "-c:a", "pcm_s16le", str(dst)],
                                  capture_output=True, timeout=180)
            if proc.returncode or not dst.is_file():
                detail = proc.stderr.decode("utf-8", "replace").strip()[-200:]
                raise TtsError("TTS response is not decodable audio" + (": " + detail if detail else ""))
            return dst.read_bytes(), True

    def synthesize(self, text: str) -> tuple[bytes, dict]:
        raw = self.request_audio(text)
        wav, converted = self.to_wav(raw)
        duration = _wav_info(wav, self.ffprobe)
        with wave.open(io.BytesIO(wav), "rb") as stream:
            info = {"duration": duration, "sample_rate": stream.getframerate(), "channels": stream.getnchannels(),
                    "bytes": len(wav), "raw_bytes": len(raw), "converted_to_wav": converted}
        return wav, info


def _auto_extract_json(obj, provider: Provider, headers: dict) -> bytes | None:
    """Best-effort extraction from common JSON audio envelopes returned by custom servers."""
    candidates = []
    if isinstance(obj, dict):
        for path in ("audio", "audio_base64", "audioContent", "data.audio", "data.audio_base64", "data", "result.audio", "result.audio_base64", "result"):
            try:
                candidates.append(_dig(obj, path))
            except (KeyError, IndexError, TypeError, ValueError):
                pass
    for value in candidates:
        if isinstance(value, str):
            if value.startswith("http://") or value.startswith("https://"):
                try:
                    request = urllib.request.Request(value, headers={"User-Agent": "video-agent-recap/3.0"})
                    data, _ = provider._open(request)
                    return data
                except TtsError:
                    continue
            text = re.sub(r"^data:[^;]+;base64,", "", value.strip())
            if len(text) > 64 and re.fullmatch(r"[A-Za-z0-9+/=\s]+", text):
                try:
                    data = base64.b64decode(text, validate=False)
                    if data:
                        return data
                except (ValueError, TypeError):
                    continue
        if isinstance(value, dict):
            nested = _auto_extract_json(value, provider, headers)
            if nested:
                return nested
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", nargs="?", type=Path, help="project.json (optional with --check)")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--check", action="store_true", help="synthesize a short test phrase and report audio info")
    parser.add_argument("--text", default="Xin chào, đây là giọng đọc thử nghiệm.")
    args = parser.parse_args()
    root = args.project.resolve().parent if args.project else Path.cwd()
    project = None
    if args.project:
        manifest = args.project.resolve()
        root = manifest.parent
        project = json.loads(manifest.read_text(encoding="utf-8-sig"))
        config = project.get("tts", {})
        if not isinstance(config, dict) or set(config) - {"env_file", "pause_ms", "pronunciations"}:
            raise TtsError("tts supports only env_file, pause_ms and pronunciations; use a private env/config file")
        env_path = args.env_file if args.env_file is not None else config.get("env_file")
    else:
        config = {}
        env_path = args.env_file
    if env_path is not None:
        env_path = Path(env_path).expanduser()
        if not env_path.is_absolute():
            env_path = root / env_path
    file_env = dotenv(env_path)

    def setting(name):
        return os.environ[name] if name in os.environ else file_env.get(name, "")

    provider = Provider(setting, root, args.ffmpeg, args.ffprobe)
    if args.check:
        if not provider.configured:
            raise TtsError("No TTS endpoint configured: set TTS_BASE_URL / TTS_SPEECH_URL or TTS_CONFIG")
        wav, info = provider.synthesize(args.text)
        work = root / "work" / "tts"
        out = work / "check.wav"
        atomic_write(out, wav)
        host = urllib.parse.urlsplit(provider.url).netloc
        print(json.dumps({"ok": True, "host": host, "model": provider.model, "voice": provider.voice or None,
                          "file": str(out), **info}, ensure_ascii=False))
        return
    if project is None:
        parser.error("project.json is required unless --check is used")
    pause = config.get("pause_ms", 250)
    if isinstance(pause, bool) or not isinstance(pause, (int, float)) or not 0 <= pause <= 60000:
        raise TtsError("pause_ms must be between 0 and 60000")
    sections = project.get("sections")
    if not isinstance(sections, list) or not sections:
        raise TtsError("sections must be a nonempty list")
    replacements = config.get("pronunciations", {})
    if not isinstance(replacements, dict):
        raise TtsError("pronunciations must be an object")
    work = root / "work" / "tts"
    descriptor = provider.describe()
    plans, ids = [], set()
    for section in sections:
        sid, text = section.get("id"), section.get("text")
        if not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", sid) or sid in ids:
            raise TtsError("Section IDs must be unique safe letters/digits/underscores/hyphens")
        if not isinstance(text, str) or not text.strip():
            raise TtsError("Every section must have nonempty text")
        ids.add(sid)
        try:
            spoken = pronunciation(text, replacements)
        except ValueError as exc:
            raise TtsError(f"Section {sid}: {exc}") from None
        identity = json.dumps({"provider": descriptor, "text": spoken}, ensure_ascii=False, separators=(",", ":"))
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
        plans.append((sid, text, spoken, work / (sid + "-" + digest + ".wav")))
    preview = [{"id": sid, "text": text, "spoken_text": spoken} for sid, text, spoken, _ in plans]
    atomic_write(work / "preview.json", (json.dumps(preview, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    cache_count = 0
    durations = {}
    if provider.configured:
        for sid, _, _, path in plans:
            if path.is_file():
                try:
                    durations[sid] = _wav_info(path.read_bytes(), args.ffprobe)
                    cache_count += 1
                except TtsError:
                    pass
    if args.plan_only:
        print(json.dumps({"sections": len(plans), "space_word_estimate": sum(len(s[2].split()) for s in plans),
                          "valid_cache_count": cache_count, "configured": provider.configured}))
        return
    if not provider.configured:
        raise TtsError("Configure a TTS server privately (TTS_BASE_URL/TTS_SPEECH_URL or TTS_CONFIG); see references/tts.md")
    rows = []
    for index, (sid, text, spoken, path) in enumerate(plans, 1):
        converted = False
        if sid not in durations:
            wav, info = provider.synthesize(spoken)
            durations[sid] = info["duration"]
            converted = bool(info["converted_to_wav"])
            atomic_write(path, wav)
        rows.append({"id": sid, "text": text, "wav": path.relative_to(root).as_posix(),
                     "raw_duration": durations[sid], "spoken_text": spoken})
        print(f"Section {index}/{len(plans)} ready" + (" (converted)" if converted else ""), flush=True)
    result = {"normalization_version": NORMALIZATION_VERSION, "pause_ms": pause,
              "pronunciations": dict(replacements), "sections": rows,
              "raw_duration": sum(durations.values())}
    atomic_write(work / "timing.json", (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print("TTS timing ready")


if __name__ == "__main__":
    try:
        main()
    except (TtsError, ValueError, OSError, TypeError, AttributeError, json.JSONDecodeError, subprocess.TimeoutExpired):
        # Never include endpoint, response bodies, manifest prose, or credentials in errors.
        exc = sys.exc_info()[1]
        print(str(exc) if isinstance(exc, (TtsError, ValueError)) else "Invalid project or local file/tool error", file=sys.stderr)
        sys.exit(1)
