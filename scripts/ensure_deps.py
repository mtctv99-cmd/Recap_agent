"""Small dependency helper shared by recap scripts.

Installs missing Python packages with uv (preferred) or pip. Set RECAP_AUTO_INSTALL=0
to disable automatic installation. Imports happen lazily inside the calling script.
"""
from __future__ import annotations

import importlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _uv() -> str | None:
    found = shutil.which("uv")
    if found:
        return found
    candidates = []
    root = os.environ.get("VIDEO_AGENT_ROOT")
    if root:
        candidates.append(Path(root) / ".tools" / "uv" / ("uv.exe" if os.name == "nt" else "uv"))
    script = Path(__file__).resolve()
    # .../.config/opencode/skills/video-agent-recap/scripts/ensure_deps.py -> nearby runtimes are rare
    candidates += [
        Path.cwd() / "video-agent" / ".tools" / "uv" / ("uv.exe" if os.name == "nt" else "uv"),
        Path.home() / "video-agent" / ".tools" / "uv" / ("uv.exe" if os.name == "nt" else "uv"),
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def _run_install(specs: list[str]) -> None:
    env = dict(os.environ)
    env.setdefault("PYTHONUTF8", "1")
    uv = _uv()
    attempts: list[tuple[list[str], str]] = []
    if uv:
        attempts.append(([uv, "pip", "install", "--python", sys.executable, *specs], "uv"))
    attempts.append(([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *specs], "pip"))
    last = ""
    for command, label in attempts:
        try:
            _log(f"[recap] installing missing dependencies with {label}: {' '.join(specs)}")
            proc = subprocess.run(command, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if proc.returncode == 0:
                return
            last = (proc.stderr or proc.stdout or "").strip()[-600:]
        except OSError as exc:
            last = str(exc)
    raise ImportError(f"Could not install dependencies ({', '.join(specs)}). Install them manually. Detail: {last}")


def ensure_modules(mapping: dict[str, str]) -> None:
    """mapping: import_name -> pip requirement. Installs all missing ones in one call."""
    missing: dict[str, str] = {}
    for module, requirement in mapping.items():
        if importlib.util.find_spec(module) is None:
            missing[module] = requirement
    if not missing:
        return
    if os.environ.get("RECAP_AUTO_INSTALL", "1").strip().lower() in ("0", "false", "no", "off"):
        raise ImportError(
            "Missing Python packages: " + ", ".join(f"{m} ({r})" for m, r in missing.items())
            + ". Automatic installation is disabled (RECAP_AUTO_INSTALL=0)."
        )
    _run_install(list(missing.values()))
    importlib.invalidate_caches()
    still = [m for m in mapping if importlib.util.find_spec(m) is None]
    if still:
        raise ImportError("Dependencies still missing after installation: " + ", ".join(still))


def ensure_tool(name: str, pip_requirement: str | None = None) -> str:
    """Return a CLI executable path, installing its package when needed."""
    found = shutil.which(name)
    if found:
        return found
    if pip_requirement:
        module = pip_requirement.split("[", 1)[0].replace("-", "_")
        ensure_modules({module: pip_requirement})
    found = shutil.which(name)
    if found:
        return found
    raise FileNotFoundError(f"Required command not found: {name}")


def python_can_run(module: str) -> bool:
    return importlib.util.find_spec(module) is not None
