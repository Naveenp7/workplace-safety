"""SafetyAI launcher - one process, one window.

    python run.py            (START.bat runs this)

* Dashboard on this computer:  http://localhost:8000   (no certificate warning)
* Phones on the same Wi-Fi:    https://<this-pc-ip>:8443  (phones only allow the camera over HTTPS;
                               a self-signed certificate is created automatically on first start)
Close this window (or press Ctrl+C, or run STOP.bat) to stop everything.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import sys
import threading
import time
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Keep the console readable for non-technical users (must be set before OpenCV is imported).
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

BACKEND = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

HTTP_PORT = int(os.environ.get("HTTP_PORT", "8000"))
HTTPS_PORT = int(os.environ.get("PHONE_HTTPS_PORT", "8443"))
os.environ["HTTP_PORT"] = str(HTTP_PORT)
os.environ["PHONE_HTTPS_PORT"] = str(HTTPS_PORT)

import uvicorn  # noqa: E402

from app.config import settings  # noqa: E402

PID_FILE = settings.DATA_DIR / "safetyai.pid"


def ensure_certificate(ip: str) -> tuple[Path, Path] | None:
    """Self-signed certificate for this PC (valid 10 years) so phone browsers can use their camera."""
    cert_dir = settings.DATA_DIR / "cert"
    cert, key = cert_dir / "cert.pem", cert_dir / "key.pem"
    marker = cert_dir / "ip.txt"
    if cert.exists() and key.exists() and marker.exists() and marker.read_text().strip() == ip:
        return cert, key
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError:
        print("  [!] 'cryptography' is not installed - phone cameras need it. Run setup.bat again.")
        return None
    cert_dir.mkdir(parents=True, exist_ok=True)
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SafetyAI on this computer")])
    sans: list[x509.GeneralName] = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    try:
        sans.append(x509.IPAddress(ipaddress.ip_address(ip)))
    except ValueError:
        pass
    now = datetime.now(timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
         .not_valid_after(now + timedelta(days=3650))
         .add_extension(x509.SubjectAlternativeName(sans), critical=False)
         .sign(k, hashes.SHA256()))
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                    serialization.NoEncryption()))
    cert.write_bytes(c.public_bytes(serialization.Encoding.PEM))
    marker.write_text(ip)
    return cert, key


def banner(ip: str, phone_ok: bool) -> None:
    line = "=" * 62
    print(f"\n{line}\n  SafetyAI is RUNNING\n{line}")
    print(f"  Dashboard (this computer):  http://localhost:{HTTP_PORT}")
    if phone_ok:
        print(f"  Phone cameras (same Wi-Fi): https://{ip}:{HTTPS_PORT}")
        print("     -> easiest: Cameras page > phone camera > 'Connect phone' QR code")
    print(f"\n  To STOP: close this window, or press Ctrl+C here.\n{line}\n")


def open_browser_when_ready() -> None:
    import urllib.request

    for _ in range(240):  # first start optimises the AI models (~1 min)
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{HTTP_PORT}/api/health", timeout=2)
            break
        except Exception:
            time.sleep(1)
    if os.environ.get("SAFETYAI_NO_BROWSER") != "1":
        webbrowser.open(f"http://localhost:{HTTP_PORT}")


async def serve() -> None:
    from app.main import app
    from app.services.camera_service import lan_ip

    ip = lan_ip()
    pair = ensure_certificate(ip)
    if pair is None:
        os.environ["PHONE_HTTPS_PORT"] = "0"
        settings.PHONE_HTTPS_PORT = 0
    else:
        settings.PHONE_HTTPS_PORT = HTTPS_PORT
    log_level = settings.LOG_LEVEL.lower()
    servers = [uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=HTTP_PORT, log_level=log_level,
                                             access_log=False))]
    if pair:
        # Same app, same cameras: the second server only adds HTTPS (startup/shutdown run once, on the first).
        servers.append(uvicorn.Server(uvicorn.Config(
            app, host="0.0.0.0", port=HTTPS_PORT, ssl_certfile=str(pair[0]), ssl_keyfile=str(pair[1]),
            lifespan="off", log_level="warning", access_log=False)))
    banner(ip, pair is not None)
    threading.Thread(target=open_browser_when_ready, daemon=True).start()
    await asyncio.gather(*(s.serve() for s in servers))


def main() -> None:
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))
    print("Starting SafetyAI... (the first start prepares the AI models - about 1 minute)")
    try:
        asyncio.run(serve())
    except KeyboardInterrupt:
        pass
    finally:
        try:
            PID_FILE.unlink()
        except OSError:
            pass
        print("SafetyAI stopped.")


if __name__ == "__main__":
    logging.getLogger("uvicorn.error").setLevel(logging.WARNING)
    main()
