# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
import io
import os
import socket
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

from support import FakeServer, IsolatedTestCase

from agiw_mcp import net


class NetTests(IsolatedTestCase):
    def request_fixture(self, raw, max_bytes):
        response = io.BytesIO(raw)
        response.status = 200
        with mock.patch.object(net, "_opener") as opener:
            opener.return_value.open.return_value = response
            return net.request_json("http://127.0.0.1:1235/x", timeout=3.0, max_bytes=max_bytes)

    def test_a_url_that_cannot_be_parsed_is_refused(self):
        with self.assertRaises(net.NetworkRefused):
            net.guard("http://[::1/models")

    def test_invalid_json_responses_are_refused(self):
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}', b"{broken", b"\xff"):
            with self.subTest(raw=raw):
                with self.assertRaises(net.HttpFailure) as ctx:
                    self.request_fixture(raw, 1024)
                self.assertEqual(ctx.exception.kind, "invalid_json")
                self.assertEqual(ctx.exception.status, 200)

    def test_response_size_limit(self):
        self.assertEqual(self.request_fixture(b'{"x":1}', 7), (200, {"x": 1}))
        with self.assertRaises(net.HttpFailure) as ctx:
            self.request_fixture(b'{"x":1}', 6)
        self.assertEqual(ctx.exception.kind, "too_large")
        self.assertEqual(ctx.exception.status, 200)

    def test_http_error_closes_body_and_reports_status(self):
        url = "http://127.0.0.1:1235/x"
        with io.BytesIO(b"busy") as body, mock.patch.object(net, "_opener") as opener:
            opener.return_value.open.side_effect = urllib.error.HTTPError(url, 429, "busy", {}, body)
            with self.assertRaises(net.HttpFailure) as ctx:
                net.request_json(url, timeout=3.0, max_bytes=1024)
            self.assertEqual((ctx.exception.kind, ctx.exception.status), ("http", 429))
            self.assertTrue(body.closed)

    def test_socket_close_failure_does_not_leave_other_sockets_or_workers_owned(self):
        permits = threading.BoundedSemaphore(2)
        first = mock.Mock()
        first.close.side_effect = OSError("socket close failed")
        second = mock.Mock()
        exchanges = []

        with (
            io.BytesIO(b'{"ok":true}') as response,
            mock.patch.object(net, "_WORKERS", permits),
            mock.patch.object(net, "_opener") as opener,
        ):
            response.status = 200

            def open_response(*_args, **_kwargs):
                exchange = net._LOCAL.exchange
                exchange.track(first)
                exchange.track(second)
                exchanges.append(exchange)
                return response

            opener.return_value.open.side_effect = open_response
            with self.assertRaises(net.HttpFailure) as ctx:
                net.request_json("http://127.0.0.1:1235/x", timeout=3.0, max_bytes=1024)
            self.assertEqual((ctx.exception.kind, ctx.exception.status), ("unreachable", None))
            self.assertTrue(response.closed)
            exchanges[0].cancel()

        first.close.assert_called_once_with()
        second.close.assert_called_once_with()
        self.assertTrue(permits.acquire(blocking=False))
        self.assertTrue(permits.acquire(blocking=False))
        self.assertFalse(permits.acquire(blocking=False))

    def test_http_status_takes_precedence_over_socket_close_failure(self):
        url = "http://127.0.0.1:1235/x"
        tracked = mock.Mock()
        tracked.close.side_effect = OSError("socket close failed")
        with io.BytesIO(b"busy") as body, mock.patch.object(net, "_opener") as opener:

            def open_response(*_args, **_kwargs):
                net._LOCAL.exchange.track(tracked)
                raise urllib.error.HTTPError(url, 429, "busy", {}, body)

            opener.return_value.open.side_effect = open_response
            with self.assertRaises(net.HttpFailure) as ctx:
                net.request_json(url, timeout=3.0, max_bytes=1024)
            self.assertEqual((ctx.exception.kind, ctx.exception.status), ("http", 429))
            self.assertTrue(body.closed)
        tracked.close.assert_called_once_with()

    def test_http_error_body_is_closed_after_caller_timeout(self):
        url = "http://127.0.0.1:1235/x"
        started = threading.Event()
        release = threading.Event()
        workers = []

        with io.BytesIO(b"busy") as body, mock.patch.object(net, "_opener") as opener:

            def open_response(*_args, **_kwargs):
                workers.append(threading.current_thread())
                started.set()
                release.wait(5.0)
                raise urllib.error.HTTPError(url, 429, "busy", {}, body)

            opener.return_value.open.side_effect = open_response
            try:
                with self.assertRaises(net.HttpFailure) as ctx:
                    net.request_json(url, timeout=0.02, max_bytes=1024)
                self.assertEqual((ctx.exception.kind, ctx.exception.status), ("timeout", None))
            finally:
                release.set()
                self.assertTrue(started.wait(5.0))
                workers[0].join(5.0)
            self.assertFalse(workers[0].is_alive())
            self.assertTrue(body.closed)

    def test_refused_redirect_closes_body_without_reading(self):
        request = urllib.request.Request("http://127.0.0.1:1235/x")
        body = mock.Mock()
        handler = net._NoRedirect()
        with self.assertRaises(net.HttpFailure) as ctx:
            handler.http_error_302(request, body, 302, "redirect", {"location": "/elsewhere"})
        self.assertEqual((ctx.exception.kind, ctx.exception.status), ("redirect", 302))
        body.close.assert_called_once_with()
        body.read.assert_not_called()

    def test_proxy_variables_are_ignored(self):
        for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY"):
            os.environ[name] = "http://127.0.0.1:9"
        # urllib's default ProxyHandler reads the proxy variables when it is built; ours must never build it.
        with mock.patch.object(urllib.request, "getproxies", side_effect=AssertionError("proxy settings read")):
            opener = net._opener()
            server = FakeServer(lambda record: (200, {"ok": True}))
            self.addCleanup(server.close)
            status, body = net.request_json(server.base + "/x", timeout=3.0, max_bytes=1024)
        self.assertFalse([h for h in opener.handlers if getattr(h, "proxies", None)])
        self.assertEqual((status, body), (200, {"ok": True}))

    def test_a_reply_cut_off_mid_body_is_unreachable(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        self.addCleanup(listener.close)

        def cut_off():
            conn, _ = listener.accept()
            with conn:
                conn.recv(65536)
                conn.sendall(
                    b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                    b'Transfer-Encoding: chunked\r\n\r\n10\r\n{"data": ['
                )

        threading.Thread(target=cut_off, daemon=True).start()
        with self.assertRaises(net.HttpFailure) as ctx:
            net.request_json(f"http://127.0.0.1:{port}/v1/models", timeout=3.0, max_bytes=8192)
        self.assertEqual(ctx.exception.kind, "unreachable")

    def test_total_deadline_against_a_trickling_server(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        stop = threading.Event()
        peer_closed = threading.Event()

        def trickle():
            conn, _ = listener.accept()
            with conn:
                conn.recv(65536)
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 4096\r\n\r\n")
                # The read doubles as the 0.2 s pace and as the close detector: the client's FIN shows up as
                # EOF and a reset as OSError right away, without waiting for a later send to be refused (on
                # Windows that takes two more sends and, on a loaded runner, can exceed a fixed join).
                conn.settimeout(0.2)
                while not stop.is_set():
                    try:
                        conn.sendall(b" ")
                        if conn.recv(65536) == b"":
                            break
                    except TimeoutError:
                        continue
                    except OSError:
                        break
            if not stop.is_set():
                peer_closed.set()

        thread = threading.Thread(target=trickle, daemon=True)
        thread.start()
        self.addCleanup(listener.close)
        self.addCleanup(stop.set)
        started = time.monotonic()
        with self.assertRaises(net.HttpFailure) as ctx:
            net.request_json(f"http://127.0.0.1:{port}/v1/models", timeout=1.0, max_bytes=8192)
        elapsed = time.monotonic() - started
        self.assertEqual(ctx.exception.kind, "timeout")
        self.assertLess(elapsed, 2.0)
        # stop is set only in cleanup, so the server can see the connection end only because the client
        # closed it. Poll for that up to a bounded wait instead of asserting after a fixed one-second join.
        self.assertTrue(peer_closed.wait(timeout=5.0), "peer connection survived timeout")
        thread.join(timeout=5.0)
        self.assertFalse(thread.is_alive(), "peer thread did not exit after the close")
        workers = [worker for worker in threading.enumerate() if worker.name == "agiw-mcp-http"]
        for worker in workers:
            worker.join(timeout=1)
        self.assertFalse(any(worker.is_alive() for worker in workers))


if __name__ == "__main__":
    unittest.main()
