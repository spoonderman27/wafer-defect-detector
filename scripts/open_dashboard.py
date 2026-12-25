"""Start the dashboard on this computer, wait until it is ready, then open the browser.

--phone: other devices in the same Wi-Fi can open it too. The page then shows a QR code for the iPhone.
"""
import ipaddress
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NEEDED = {"wafer.db": "the database", "models/best.onnx": "the model", "models/final.json": "the model settings",
          "reports/dashboard_quality.json": "the test results", "app/ideas.json": "the list of ideas"}
PORTS = range(8765, 8785)
THIS_COMPUTER = "127.0.0.1"


def home_address() -> str | None:
    """The address of this computer in the Wi-Fi. Nothing is sent: Windows only says which way it would take."""
    if "WAFER_HOST" in os.environ:
        return os.environ["WAFER_HOST"]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            address = ipaddress.ip_address(s.getsockname()[0])
        except OSError:
            return None
    at_home = address.is_private and not address.is_loopback and not address.is_link_local
    return str(address) if at_home else None


def is_ours(host: str, port: int) -> bool:
    """True if this dashboard already runs on the port."""
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/", timeout=2) as r:
            return "Wafer defect detector" in r.read(4000).decode("utf-8", "replace")
    except (OSError, ValueError):
        return False


def is_free(host: str, port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def is_ready(host: str, port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/health", timeout=2) as r:
            return json.loads(r.read()).get("status") == "ok"
    except (OSError, ValueError):
        return False


def main() -> int:
    show, phone = "--no-browser" not in sys.argv, "--phone" in sys.argv
    missing = [f"{name} ({what})" for name, what in NEEDED.items() if not (ROOT / name).is_file()]
    if missing:
        print("The dashboard cannot start. These files are missing:")
        print("\n".join(f"  - {m}" for m in missing))
        print('Open README.md and follow "How to run it".')
        return 1
    host = home_address() if phone else THIS_COMPUTER
    if host is None:
        print("This computer is not in a home network. Connect it to the same Wi-Fi as the iPhone, turn off a VPN, and try again.")
        return 1
    page = "/#/about" if phone else ""       # the page with the QR code
    running = next((p for p in PORTS if not is_free(host, p) and is_ours(host, p)), None)
    if running:
        print(f"The dashboard already runs: http://{host}:{running}")
        if show:
            webbrowser.open(f"http://{host}:{running}{page}")
        return 0
    port = next((p for p in PORTS if is_free(host, p)), None)
    if port is None:
        print("No free port was found. Restart the computer and try again.")
        return 1

    address = f"http://{host}:{port}"
    print("Starting the dashboard. This takes a few seconds ...")
    if phone:
        print("Windows may ask if Python may use the network. Allow it only for private networks (your home).")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", host, "--port", str(port), "--log-level", "warning"],
                              cwd=ROOT, env=os.environ | {"PYTHONUTF8": "1"} | ({"WAFER_ADDRESS": address} if phone else {}))
    try:
        end = time.time() + 90
        while not is_ready(host, port):
            if server.poll() is not None:
                print("The server stopped while it was starting. The message above says why.")
                return 1
            if time.time() > end:
                print("The server did not answer in 90 seconds. Close this window and try again.")
                return 1
            time.sleep(0.3)
        print(f"\nReady: {address}")
        if phone:
            print("Every device in this Wi-Fi can open it now. Point the camera of the iPhone at the code on the page.\nClose this window to stop it.")
        else:
            print("It only runs on this computer. Close this window to stop the dashboard.")
        if show:
            threading.Thread(target=webbrowser.open, args=(address + page,), daemon=True).start()
        server.wait()
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        if server.poll() is None:
            server.terminate()


if __name__ == "__main__":
    sys.exit(main())
