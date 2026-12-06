"""Generate and cache only the silent, approved Alef Bot HTML credit."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent / "assets" / "brand"
HTML = BRAND / "alefbot-sponsor.html"
MUSIC = BRAND / "first-light-particles.ogg"
CAPTURE = HERE / "capture_sponsor.mjs"
SOURCE_ASSETS = (
    BRAND / "alefbot-logo.png",
    BRAND.parent / "fonts" / "Assistant-Regular.ttf",
    BRAND.parent / "fonts" / "Assistant-Bold.ttf",
)


def cache_key(seconds):
    digest = hashlib.sha256(f"watchzekal-sponsor|1280x720|25fps|{seconds}s|".encode("ascii"))
    for path in (HTML, CAPTURE, *SOURCE_ASSETS):
        digest.update(path.name.encode("utf-8") + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def cache_dir():
    override = os.environ.get("WATCHZEKAL_CACHE_DIR")
    if override:
        return Path(override).expanduser().resolve() / "sponsor"
    base = os.environ.get("LOCALAPPDATA" if os.name == "nt" else "XDG_CACHE_HOME")
    return (Path(base) if base else Path.home() / ".cache") / "watchzekal" / "sponsor"


@contextmanager
def cache_lock(path):
    # The OS releases this lock if the renderer dies. The empty lock file can safely remain.
    with path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            if lock.tell() == 0:
                lock.write(b"0")
                lock.flush()
            until = time.monotonic() + 180
            while True:
                lock.seek(0)
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= until:
                        raise ValueError("Timed out waiting for another sponsor render.")
                    time.sleep(0.25)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield


def find_chromium():
    override = os.environ.get("CHROMIUM_BIN")
    candidates = [override] if override else [
        "chromium", "chromium-browser", "google-chrome", "chrome", "msedge",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    if os.name == "nt" and not override:
        for folder in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            if os.environ.get(folder):
                root = Path(os.environ[folder])
                candidates.extend(str(root / suffix) for suffix in (
                    "Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe",
                    "Chromium/Application/chrome.exe",
                ))
    for candidate in candidates:
        exe = shutil.which(candidate)
        if not exe:
            continue
        if os.name != "nt":  # Windows chrome.exe may open a GUI instead of reporting a version.
            try:
                result = subprocess.run([exe, "--version"], capture_output=True, timeout=5)
                if result.returncode:
                    continue
            except (OSError, subprocess.SubprocessError):
                continue
        return exe
    raise ValueError("No compatible Chromium found; install one or set CHROMIUM_BIN to its executable.")


def sponsor_video(seconds):
    from render_watch import validate_outro_video

    if type(seconds) is not int or not 1 <= seconds <= 30:
        raise ValueError("Sponsor duration must be an integer from 1 to 30 seconds.")
    key = cache_key(seconds)
    directory = cache_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    clip = directory / f"{key}.mp4"
    with cache_lock(directory / f"{key}.lock"):
        if clip.is_file():
            try:
                validate_outro_video(clip, seconds)
                return clip
            except (ValueError, subprocess.SubprocessError):
                clip.unlink()
        chromium = find_chromium()
        node = shutil.which("node")
        if not node:
            raise ValueError("Node.js 22+ is required only to generate the sponsor HTML video.")
        with tempfile.TemporaryDirectory(prefix=".build-", dir=directory) as temp:
            rendered = Path(temp) / "sponsor.mp4"
            print(f"Rendering {seconds}s sponsor from approved local HTML.", file=sys.stderr, flush=True)
            result = subprocess.run(
                [node, str(CAPTURE), chromium, str(HTML), str(seconds), str(rendered)],
                capture_output=True, text=True, timeout=170,
            )
            if result.returncode:
                raise ValueError("Could not render sponsor from HTML: " + result.stderr.strip()[-1800:])
            validate_outro_video(rendered, seconds)
            os.chmod(rendered, 0o600)
            os.replace(rendered, clip)
    return clip
