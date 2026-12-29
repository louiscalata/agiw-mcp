# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Bounded HTTP helpers. All outbound requests in this package go through here.

Redirects are refused, proxy settings are ignored, every request has one total
deadline, response bodies are size-capped, and in test mode any URL whose host
is not a loopback literal is refused before a socket opens.
"""

from __future__ import annotations

from contextlib import ExitStack, suppress
import http.client
import json
import socket
import threading
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .config import test_mode
from .jsonutil import reject_nonfinite, unique_object_pairs

# Even DNS or TLS setup that cannot be interrupted may occupy only two workers.
_WORKERS = threading.BoundedSemaphore(2)
_LOCAL = threading.local()


class _Exchange:
    def __init__(self):
        self.lock = threading.Lock()
        self.cancelled = False
        self.sockets = []

    def track(self, sock):
        with self.lock:
            if self.cancelled:
                sock.close()
                raise OSError("request cancelled")
            self.sockets.append(sock)

    def cancel(self):
        with self.lock:
            self.cancelled = True
            sockets, self.sockets = self.sockets, []
        with ExitStack() as closes:
            for sock in sockets:
                closes.callback(sock.close)
            for sock in sockets:
                with suppress(OSError):
                    sock.shutdown(socket.SHUT_RDWR)


class _TrackSockets:
    def connect(self):
        super().connect()
        _LOCAL.exchange.track(self.sock)


class _HTTPConnection(_TrackSockets, http.client.HTTPConnection):
    pass


class _HTTPSConnection(_TrackSockets, http.client.HTTPSConnection):
    pass


class _HTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_HTTPConnection, req)


class _HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPSConnection, req, context=self._context)


LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


class NetworkRefused(Exception):
    """A URL was refused by policy before any connection was attempted."""


class HttpFailure(Exception):
    """A request failed. ``kind`` is a fixed word; no response text is kept."""

    def __init__(self, kind: str, status: int | None = None):
        super().__init__(kind)
        self.kind = kind
        self.status = status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        with suppress(Exception):
            fp.close()
        raise HttpFailure("redirect", code)


def is_loopback_url(url: str) -> bool:
    try:
        return urlsplit(url).hostname in LOOPBACK_HOSTS
    except ValueError:
        return False


def guard(url: str) -> None:
    if not isinstance(url, str):
        raise NetworkRefused("unsupported URL")
    try:
        scheme = urlsplit(url).scheme
    except ValueError:
        raise NetworkRefused("unsupported URL") from None
    if scheme not in ("http", "https"):
        raise NetworkRefused("unsupported URL")
    if test_mode() and not is_loopback_url(url):
        raise NetworkRefused("test mode refuses non-loopback URLs")


def _opener():
    # Never use HTTP(S)_PROXY or system proxies: loopback traffic stays local, and the Jev request goes
    # straight to the endpoint named in the consent disclosure.
    return urllib.request.build_opener(_NoRedirect(), urllib.request.ProxyHandler({}), _HTTPHandler(), _HTTPSHandler())


def encode_json_body(body: dict) -> bytes:
    """Encode the JSON request bytes used by both the HTTP sender and its audit hash."""
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def request_json(
    url: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    headers: dict | None = None,
    timeout: float,
    max_bytes: int,
) -> tuple[int, object]:
    """Send one request and parse a JSON response. Never retries.

    ``timeout`` bounds the whole exchange (connect, headers and body), not only each socket read, so a
    server that trickles bytes cannot hold the caller past it."""
    guard(url)
    data = None
    all_headers = {"Accept": "application/json"}
    if body is not None:
        data = encode_json_body(body)
        all_headers["Content-Type"] = "application/json"
    all_headers.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=all_headers)
    outcome: dict = {}
    if not _WORKERS.acquire(blocking=False):
        raise HttpFailure("busy")
    active = _Exchange()

    def exchange() -> None:
        _LOCAL.exchange = active
        try:
            try:
                with _opener().open(req, timeout=timeout) as resp:
                    outcome["raw"] = resp.read(max_bytes + 1)
                    outcome["status"] = resp.status
            except urllib.error.HTTPError as exc:
                status = exc.code
                with suppress(Exception):
                    exc.close()
                outcome["error"] = HttpFailure("http", status)
            finally:
                try:
                    active.cancel()
                except OSError as exc:
                    outcome.setdefault("error", exc)
        except BaseException as exc:  # noqa: BLE001 - handed to the caller's thread below
            outcome["error"] = exc
        finally:
            _WORKERS.release()
            del _LOCAL.exchange

    worker = threading.Thread(target=exchange, name="agiw-mcp-http", daemon=True)
    try:
        worker.start()
    except BaseException:
        _WORKERS.release()
        raise
    worker.join(timeout)
    if worker.is_alive():
        try:
            active.cancel()
        except OSError as exc:
            raise HttpFailure("timeout") from exc
        raise HttpFailure("timeout")
    try:
        if "error" in outcome:
            raise outcome["error"]
        raw, status = outcome["raw"], outcome["status"]
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        # HTTPException covers a reply cut off mid-body (IncompleteRead) or a garbled status line:
        # the server is not answering usefully, which callers report as unreachable.
        raise HttpFailure("unreachable") from None
    if len(raw) > max_bytes:
        raise HttpFailure("too_large", status)
    try:
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object_pairs, parse_constant=reject_nonfinite)
    except (UnicodeError, ValueError, RecursionError):
        raise HttpFailure("invalid_json", status) from None
    return status, parsed
