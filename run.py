"""Clipper single entrypoint runner.

Usage:
    python run.py                 # Start server and open browser
    python run.py youtube-login   # Authorize YouTube OAuth 2.0
"""

import os
import sys
import shutil
import subprocess
import threading
import time
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
VENV_DIR = ROOT_DIR / ".venv"

def get_venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"

def _find_compatible_python() -> str | None:
    """Find a Python < 3.15 executable when the current interpreter is too new for onnxruntime."""
    candidates: list[list[str]] = []
    if os.name == "nt":
        for ver in ("-3.14", "-3.13", "-3.12", "-3.11"):
            candidates.append(["py", ver])
        home = Path.home()
        for folder in ("anaconda3", "miniconda3"):
            p = home / folder / "python.exe"
            if p.exists():
                candidates.append([str(p)])
    else:
        for ver in ("python3.14", "python3.13", "python3.12", "python3.11"):
            found = shutil.which(ver)
            if found:
                candidates.append([found])

    for cmd in candidates:
        try:
            res = subprocess.run(
                cmd + ["-c", "import sys; print(sys.executable); sys.exit(0 if (3, 10) <= sys.version_info[:2] < (3, 15) else 1)"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip().splitlines()[-1]
        except Exception:
            continue
    return None

def ensure_venv_and_reexec() -> None:
    """Ensures a virtual environment exists and re-executes inside it if needed."""
    is_in_venv = (sys.prefix != sys.base_prefix) or ("VIRTUAL_ENV" in os.environ)
    if is_in_venv:
        return

    venv_python = get_venv_python()
    if not venv_python.exists():
        print("Creating virtual environment in .venv...")
        if sys.version_info >= (3, 15):
            compat_py = _find_compatible_python()
            if not compat_py:
                raise RuntimeError(
                    f"Python {sys.version_info.major}.{sys.version_info.minor} is not yet supported by onnxruntime "
                    "(required by faster-whisper). Please install Python 3.12-3.14 and re-run."
                )
            print(f"Using compatible Python: {compat_py}")
            subprocess.run([compat_py, "-m", "venv", str(VENV_DIR)], check=True)
        else:
            import venv
            venv.create(VENV_DIR, with_pip=True)

        print("Installing requirements from requirements.txt...")
        pip_cmd = [str(venv_python), "-m", "pip", "install", "-r", str(ROOT_DIR / "requirements.txt")]
        try:
            subprocess.run(pip_cmd, check=True)
        except Exception:
            shutil.rmtree(VENV_DIR, ignore_errors=True)
            raise

    # Re-execute with venv python
    cmd = [str(venv_python)] + sys.argv
    sys.exit(subprocess.call(cmd))

def check_ffmpeg() -> bool:
    """Verify ffmpeg is installed or discoverable."""
    # Add winget package paths to PATH if on Windows
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        if local_app_data:
            winget_pkgs = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
            if winget_pkgs.exists():
                for p in winget_pkgs.glob("**/ffmpeg.exe"):
                    os.environ["PATH"] = f"{p.parent};{os.environ.get('PATH', '')}"
                    break

    found = shutil.which("ffmpeg")
    if not found:
        print("\n" + "!" * 60)
        print("WARNING: FFmpeg was not found in your system PATH.")
        print("Please install FFmpeg to process videos:")
        print("  Windows: winget install Gyan.FFmpeg")
        print("  macOS:   brew install ffmpeg")
        print("  Linux:   sudo apt install ffmpeg")
        print("!" * 60 + "\n")
        return False
    return True

def open_browser_delayed(url: str, delay: float = 1.5):
    """Opens browser after server has started listening."""
    def _open():
        time.sleep(delay)
        try:
            webbrowser.open(url)
        except Exception:
            pass
    t = threading.Thread(target=_open, daemon=True)
    t.start()

def main():
    ensure_venv_and_reexec()

    # Subcommand: youtube-login
    if len(sys.argv) > 1 and sys.argv[1] == "youtube-login":
        from clipper.youtube import run_desktop_auth_flow
        success = run_desktop_auth_flow()
        sys.exit(0 if success else 1)

    check_ffmpeg()

    url = "http://127.0.0.1:8000"
    print("\n" + "=" * 60)
    print("  🔥 Clipping Final Boss — Local AI Video & Stream Clipper")
    print(f"  👉 Open {url}")
    print("  🔒 Local only: bound to 127.0.0.1:8000")
    print("  ⌨️  Press Ctrl+C to stop")
    print("=" * 60 + "\n")

    open_browser_delayed(url)

    import uvicorn
    uvicorn.run("clipper.api:app", host="127.0.0.1", port=8000, reload=False, log_level="info")

if __name__ == "__main__":
    main()
