#!/usr/bin/env python3
"""
Web page to pick the mode and the brightness from a phone or laptop.

Runs as its own service next to main.py and never touches the LEDs: it only writes
override.json, which main.py and the running mode pick up like any config change.
It listens only while "remote" is set in config.json, so it is off by default.
"""

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from core import config  # noqa: E402

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
DEFAULT_PORT = 8080
CHECK_INTERVAL = 5  # seconds between checks whether "remote" changed in the config
MAX_BODY = 1000  # bytes; requests are tiny


def state():
    """What the page shows: the modes to pick from and what applies right now."""
    loaded = config.load()
    override = config.load_override()
    active = config.active(loaded, override=override)
    return {
        "modes": [name for name in config.available_modes() if not config.missing_setting(name, active)],
        "mode": active.get("mode"),
        "brightness": config.brightness(active),
        "overridden": sorted(config.overridden(loaded, override)),
    }


def changes(body):
    """The valid choices in a request body, as {key: value}. Raises ValueError otherwise."""
    if not isinstance(body, dict) or not body or set(body) - set(config.OVERRIDE_KEYS):
        raise ValueError('use "mode" and/or "brightness"')
    if "mode" in body and body["mode"] not in config.available_modes():
        raise ValueError(f"unknown mode {body['mode']!r}")
    if "brightness" in body:
        value = body["brightness"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ValueError("brightness must be a number from 0 to 1")
    return body


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            with open(PAGE, "rb") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
        elif self.path == "/state":
            self._send_state()
        else:
            self._send(404, b"Not found", "text/plain")

    def do_POST(self):
        # Only JSON: a form on another website can't send that, so it can't operate the matrix
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            return self._send(415, b"Use Content-Type: application/json", "text/plain")
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= MAX_BODY:
                raise ValueError("request too large")
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/set":
                config.save_override(changes(body))
            elif self.path == "/reset":
                config.save_override(None)
            else:
                return self._send(404, b"Not found", "text/plain")
        except ValueError as e:
            return self._send(400, str(e).encode(), "text/plain")
        self._send_state()

    def _send_state(self):
        try:
            body = json.dumps(state()).encode()
        except (OSError, ValueError) as e:
            return self._send(500, f"Could not read config: {e}".encode(), "text/plain")
        self._send(200, body, "application/json")

    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # the page asks for the state every few seconds; keep that out of the log


def wanted_port(current):
    """The port to listen on according to the config, None for off."""
    try:
        remote = config.load().get("remote")
    except (OSError, ValueError):
        return current  # config is being edited or unreadable; keep things as they are
    if remote is True:
        return DEFAULT_PORT
    if isinstance(remote, dict):
        port = remote.get("port", DEFAULT_PORT)
        if isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536:
            return port
        config.warn_once(f"Ignoring invalid remote.port {port!r} (use a number, like {DEFAULT_PORT})")
        return DEFAULT_PORT
    if remote not in (None, False):
        config.warn_once(f'Ignoring invalid remote {remote!r} (use true or {{"port": {DEFAULT_PORT}}})')
    return None


def main():
    server = None
    port = None

    while True:
        wanted = wanted_port(port)
        if wanted != port or (wanted and server is None):
            if server:
                server.shutdown()
                server.server_close()
                server = None
                print("Remote stopped")
            port = wanted
            if port:
                try:
                    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
                except OSError as e:
                    config.warn_once(f"Could not start the remote on port {port}: {e}")
                else:
                    server.daemon_threads = True
                    threading.Thread(target=server.serve_forever, daemon=True).start()
                    print(f"Remote listening on port {port}")
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
