#!/usr/bin/env python3
"""
Sentinel Eye (P-Senti) - Unified Demonstration Launcher
========================================================
Single-command launcher for university major project demonstration.
Validates dependencies, checks ports, launches FastAPI backend & Vite frontend,
polls system health, and coordinates graceful shutdown.

Usage:
    python run_demo.py [--no-browser] [--backend-only] [--frontend-only]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import List, Optional

# Ensure workspace root is working directory
WORKSPACE_ROOT = Path(__file__).resolve().parent
os.chdir(WORKSPACE_ROOT)

# Ensure immediate line-buffered console output across platforms
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(line_buffering=True)

BACKEND_HOST = "127.0.0.1"
BACKEND_PORT = 8000
FRONTEND_PORT = 5173

BANNER = r"""
================================================================================
     ____             ____             _   _ 
    |  _ \           / ___|  ___ _ __ | |_(_)
    | |_) | _____    \___ \ / _ \ '_ \| __| |
    |  __/ |_____|    ___) |  __/ | | | |_| |
    |_|              |____/ \___|_| |_|\__|_|
    
    SENTINEL EYE: Autonomous Maritime Surveillance & Oil Spill Intelligence
    Final Year Major Project Demonstration Suite | Milestone v1.0
================================================================================
"""


def check_port_open(host: str, port: int) -> bool:
    """Return True if port is actively accepting TCP connections."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            return s.connect_ex((host, port)) == 0
    except OSError:
        return False


def check_preflight_environment() -> None:
    """Validate runtime environment, Python dependencies, and data fixtures."""
    print("[*] Running pre-flight system checks...")

    # 1. Python version check
    if sys.version_info < (3, 10):
        print(f"[!] ERROR: Python 3.10+ required. Detected Python {sys.version}")
        sys.exit(1)
    print(f"    [+] Python runtime: {sys.version.split()[0]} OK")

    # 2. Python core imports
    required_modules = [
        ("fastapi", "FastAPI"),
        ("uvicorn", "Uvicorn"),
        ("pydantic", "Pydantic"),
        ("numpy", "NumPy"),
        ("scipy", "SciPy"),
        ("reportlab", "ReportLab"),
        ("PIL", "Pillow"),
    ]
    missing = []
    for mod_name, label in required_modules:
        try:
            __import__(mod_name)
            print(f"    [+] Core dependency: {label} OK")
        except ImportError:
            missing.append(label)

    if missing:
        print(f"[!] ERROR: Missing required Python dependencies: {', '.join(missing)}")
        print("    Run: pip install -r requirements.txt")
        sys.exit(1)

    # 3. Canonical data fixtures check
    canonical_scenes = [
        WORKSPACE_ROOT / "data" / "sample" / "sar" / "strait_of_malacca_spill",
        WORKSPACE_ROOT / "data" / "sample" / "sar" / "coastal_patrol",
    ]
    for scene_dir in canonical_scenes:
        if not scene_dir.exists():
            print(f"[!] ERROR: Required demonstration scene missing: {scene_dir}")
            sys.exit(1)
        print(f"    [+] Demonstration scene fixture: {scene_dir.name} OK")

    # 4. Node.js & npm check
    npm_path = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm_path:
        print("[!] WARNING: 'npm' was not found on PATH. Frontend auto-launch might fail.")
    else:
        print(f"    [+] Frontend toolchain: npm detected OK")

    print("[*] Pre-flight verification completed successfully.\n")


def terminate_process(proc: Optional[subprocess.Popen], name: str) -> None:
    """Gracefully terminate a child process and its process tree on Windows/POSIX."""
    if proc is None or proc.poll() is not None:
        return
    print(f"[*] Stopping {name} (PID: {proc.pid})...")
    try:
        if os.name == "nt":
            # On Windows, taskkill /F /T kills child tree (important for npm -> node)
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        else:
            proc.terminate()
            proc.wait(timeout=3)
    except Exception as e:
        try:
            proc.kill()
        except Exception:
            pass
    print(f"    [+] {name} stopped.")


def poll_backend_health(port: int = BACKEND_PORT, timeout_seconds: float = 20.0) -> bool:
    """Poll the backend /api/v1/health endpoint until healthy or timeout."""
    url = f"http://{BACKEND_HOST}:{port}/api/v1/health"
    start_time = time.time()
    print(f"[*] Waiting for FastAPI backend to report healthy ({url})...")

    while time.time() - start_time < timeout_seconds:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "P-Senti-Launcher/1.0"})
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status == 200:
                    payload = json.loads(resp.read().decode("utf-8"))
                    if payload.get("status") == "healthy":
                        modules = payload.get("modules", {})
                        ready_count = sum(
                            1 for k, v in modules.items()
                            if k != "details" and (v == "ready" or (isinstance(v, dict) and v.get("status") == "ready"))
                        )
                        print(f"    [+] Backend is healthy! {ready_count}/5 domain engines operational.")
                        return True
        except (urllib.error.URLError, ConnectionResetError, socket.timeout, OSError):
            pass
        time.sleep(0.5)

    print(f"[!] ERROR: Backend did not respond within {timeout_seconds} seconds.")
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Sentinel Eye Demonstration Launcher")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    parser.add_argument("--backend-only", action="store_true", help="Launch only FastAPI backend")
    parser.add_argument("--frontend-only", action="store_true", help="Launch only Vite frontend")
    parser.add_argument("--port", type=int, default=BACKEND_PORT, help="Backend port (default: 8000)")
    parser.add_argument("--frontend-port", type=int, default=FRONTEND_PORT, help="Frontend port (default: 5173)")
    args = parser.parse_args()

    print(BANNER)

    check_preflight_environment()

    # Port checks
    backend_running_already = check_port_open(BACKEND_HOST, args.port)
    frontend_running_already = check_port_open(BACKEND_HOST, args.frontend_port)

    backend_proc: Optional[subprocess.Popen] = None
    frontend_proc: Optional[subprocess.Popen] = None

    def cleanup(*_):
        print("\n\n[*] Initiating graceful shutdown of Sentinel Eye demonstration...")
        terminate_process(frontend_proc, "Frontend Dev Server")
        terminate_process(backend_proc, "FastAPI Backend Service")
        print("[*] Demonstration session ended cleanly. Goodbye.\n")
        sys.exit(0)

    signal.signal(signal.SIGINT, cleanup)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, cleanup)

    try:
        # 1. Start Backend if requested
        if not args.frontend_only:
            if backend_running_already:
                print(f"[*] Port {args.port} is already in use. Checking if it is an existing P-Senti instance...")
                if poll_backend_health(port=args.port, timeout_seconds=3.0):
                    print(f"    [+] Reusing active backend on http://{BACKEND_HOST}:{args.port}")
                else:
                    print(f"[!] ERROR: Port {args.port} is occupied by another non-Sentinel-Eye process.")
                    return 1
            else:
                print(f"[*] Starting FastAPI backend service on http://{BACKEND_HOST}:{args.port}...")
                backend_cmd = [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.app.main:app",
                    "--host",
                    BACKEND_HOST,
                    "--port",
                    str(args.port),
                ]
                backend_proc = subprocess.Popen(
                    backend_cmd,
                    cwd=str(WORKSPACE_ROOT),
                    env=os.environ.copy(),
                )

                if not poll_backend_health(port=args.port, timeout_seconds=20.0):
                    terminate_process(backend_proc, "Backend")
                    return 1

        # 2. Start Frontend if requested
        if not args.backend_only:
            if frontend_running_already:
                print(f"[*] Port {args.frontend_port} is already listening. Reusing existing frontend server.")
            else:
                frontend_dir = WORKSPACE_ROOT / "frontend"
                if not frontend_dir.exists():
                    print(f"[!] ERROR: Frontend directory not found: {frontend_dir}")
                    terminate_process(backend_proc, "Backend")
                    return 1

                npm_bin = shutil.which("npm.cmd") if os.name == "nt" else shutil.which("npm")
                if not npm_bin:
                    print("[!] ERROR: npm executable not found on system PATH.")
                    terminate_process(backend_proc, "Backend")
                    return 1

                print(f"[*] Starting Vite frontend server on http://{BACKEND_HOST}:{args.frontend_port}...")
                frontend_cmd = [
                    npm_bin,
                    "run",
                    "dev",
                    "--",
                    "--host",
                    BACKEND_HOST,
                    "--port",
                    str(args.frontend_port),
                ]
                frontend_proc = subprocess.Popen(
                    frontend_cmd,
                    cwd=str(frontend_dir),
                    env=os.environ.copy(),
                )
                time.sleep(2.0)

        # 3. Display Connection Details
        dashboard_url = f"http://{BACKEND_HOST}:{args.frontend_port}"
        docs_url = f"http://{BACKEND_HOST}:{args.port}/docs"
        health_url = f"http://{BACKEND_HOST}:{args.port}/api/v1/health"

        print("\n" + "=" * 80)
        print(" [+] SENTINEL EYE SYSTEM IS FULLY OPERATIONAL")
        print("=" * 80)
        print(f"   * Tactical Operations Dashboard: {dashboard_url}")
        print(f"   * FastAPI Swagger Documentation: {docs_url}")
        print(f"   * API Health & Telemetry Endpoint: {health_url}")
        print("=" * 80)
        print("\nDEMONSTRATION RUNBOOK STEPS:")
        print("   1. Open the Tactical Dashboard in your web browser.")
        print("   2. Verify System Status badge indicates all 5 engines are 'ONLINE'.")
        print("   3. Select scenario: 'Strait of Malacca Major Oil Discharge'.")
        print("   4. Click [+ Run Investigation] with default wind (5.0 m/s @ 240 deg).")
        print("   5. Inspect Tactical Map: radar preview, slicks, and candidate vessels.")
        print("   6. Use Time-Scrubber to step through Lagrangian drift dispersion.")
        print("   7. Inspect Intelligence Drawer: review candidate scores and CPA.")
        print("   8. Click [Evidence Dossier] -> [Download PDF] to export ReportLab report.")
        print("   9. Switch to 'Coastal Patrol' to demonstrate land masking & clean sea.")
        print("\n[!] Press Ctrl+C at any time to shut down all servers gracefully.\n")

        # 4. Open browser if requested
        if not args.no_browser and not args.backend_only:
            time.sleep(1.0)
            try:
                webbrowser.open(dashboard_url)
            except Exception:
                pass

        # 5. Keep main process alive
        while True:
            time.sleep(1.0)
            if backend_proc and backend_proc.poll() is not None:
                print("[!] Backend process exited unexpectedly.")
                break
            if frontend_proc and frontend_proc.poll() is not None:
                print("[!] Frontend process exited unexpectedly.")
                break

    except KeyboardInterrupt:
        cleanup()
    except Exception as exc:
        print(f"[!] Unexpected error during execution: {exc}")
        cleanup()

    return 0


if __name__ == "__main__":
    sys.exit(main())
