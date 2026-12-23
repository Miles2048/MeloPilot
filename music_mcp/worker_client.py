"""Serialized newline-delimited requests over the server's private child pipes."""
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading

ERRORS = {"AUTH_REQUIRED", "AUTH_EXPIRED", "LOGIN_IN_PROGRESS", "LIBRARY_FORBIDDEN",
          "STOREFRONT_UNKNOWN", "BROWSER_UNAVAILABLE", "INCOMPLETE_PAGE", "READ_FAILED",
          "BROWSER_TIMEOUT", "INVALID_BROWSER", "PROFILE_BUSY", "BROWSER_WORKER_FAILED"}


def _receive(stream, replies):
    try:
        for line in stream:
            replies.put(line)
    finally:
        replies.put(None)


class WorkerClient:
    def __init__(self, manage):
        self.manage = manage
        self.lock = threading.RLock()
        self.child = None

    def start(self):
        worker = "--worker" if getattr(sys, "frozen", False) else str(
            Path(__file__).resolve().parents[1] / "browser_worker.py")
        args = [sys.executable, worker] + (["--manage"] if self.manage else [])
        self.child = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL)
        self.replies = queue.Queue()
        self.reader = threading.Thread(target=_receive, args=(self.child.stdout, self.replies), daemon=True)
        self.reader.start()

    def close(self):
        with self.lock:
            child, self.child = self.child, None
            if child is None:
                return
            try:
                child.stdin.close()
            except OSError:
                pass
            try:
                child.wait(timeout=4)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            self.reader.join(timeout=1)
            child.stdout.close()

    def call(self, operation, params):
        with self.lock:
            try:
                if self.child is None or self.child.poll() is not None:
                    self.close()
                    self.start()
                self.child.stdin.write(json.dumps(dict(operation=operation, params=params)).encode() + b"\n")
                self.child.stdin.flush()
                line = self.replies.get(timeout=120)
                reply = json.loads(line or b"")
                if not isinstance(reply, dict) or not ({"result", "error"} & reply.keys()):
                    raise ValueError
            except queue.Empty:
                self.close()
                raise TimeoutError("BROWSER_TIMEOUT") from None
            except (OSError, ValueError):
                self.close()
                raise RuntimeError("BROWSER_WORKER_FAILED") from None
            if "error" in reply:
                code = reply["error"]
                if not isinstance(code, str) or code not in ERRORS:
                    code = "BROWSER_WORKER_FAILED"
                raise RuntimeError(code)
            return reply["result"]
