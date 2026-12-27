"""Temporary loopback TLS test using the built dashboard and a test-only key."""

import base64
import hashlib
import os
import secrets
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import HTTPSHandler, ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]


def serve(folder):
    import uvicorn

    from backend import private

    private.TOKEN = folder / "test-token"
    uvicorn.run(
        private.create_app(),
        host="127.0.0.1",
        port=int(os.environ["TEST_PORT"]),
        ssl_certfile=str(folder / "cert.pem"),
        ssl_keyfile=str(folder / "key.pem"),
        proxy_headers=False,
        access_log=False,
        log_level="warning",
    )


def test_browser(origin, token, pin):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path="/usr/bin/chromium",
            args=["--ignore-certificate-errors-spki-list=" + pin],
        )
        for width in (320, 390, 1280):
            context = browser.new_context(viewport={"width": width, "height": 900})
            page = context.new_page()
            page.set_default_timeout(6000)
            page.goto(origin)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.get_by_label("Access key").fill("invalid")
            page.get_by_role("button", name="Sign in").click()
            expect(page.get_by_role("alert")).to_be_visible()
            page.get_by_label("Access key").fill(token)
            page.get_by_role("button", name="Sign in").click()
            expect(page.get_by_role("heading", name="New launches")).to_be_visible()
            expect(page.get_by_text("Manual mode", exact=False)).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert "__Host-tda" not in page.evaluate("document.cookie")
            page.get_by_role("link", name="Activity", exact=True).click()
            expect(
                page.get_by_text("Scans and assessments run manually.")
            ).to_be_visible()
            page.get_by_role("button", name="Sign out").click()
            expect(page.get_by_label("Access key")).to_be_visible()
            assert page.evaluate("fetch('/api/health').then(r=>r.status)") == 401
            context.close()
            print(width, "login, protected activity, logout and API revocation passed")
        browser.close()


def check(folder):
    token = secrets.token_hex(32)
    path = folder / "test-token"
    path.write_text(token)
    path.chmod(0o600)
    cert = folder / "cert.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-days",
            "1",
            "-nodes",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            folder / "key.pem",
            "-out",
            cert,
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    key = subprocess.check_output(["openssl", "x509", "-in", cert, "-pubkey", "-noout"])
    der = subprocess.check_output(
        ["openssl", "pkey", "-pubin", "-outform", "DER"], input=key
    )
    pin = base64.b64encode(hashlib.sha256(der).digest()).decode()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"https://127.0.0.1:{port}"
    context = ssl.create_default_context(cafile=str(cert))
    opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context))
    server = subprocess.Popen(
        [ROOT / ".venv/bin/python", __file__, "--serve", folder],
        cwd=ROOT,
        env={
            **os.environ,
            "TDA_ORIGIN": origin,
            "TEST_PORT": str(port),
            "PYTHONPATH": str(ROOT),
        },
    )
    try:
        for _ in range(60):
            if server.poll() is not None:
                raise RuntimeError("Test server stopped")
            try:
                with opener.open(origin, timeout=2) as response:
                    assert b"Access key" in response.read()
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError("Loopback TLS verification failed")
        test_browser(origin, token, pin)
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--serve":
        serve(Path(sys.argv[2]))
    else:
        with TemporaryDirectory() as temp:
            check(Path(temp))
