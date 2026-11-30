"""Request-scoped progress and cancellation for streamed assistant replies."""

from contextvars import ContextVar
from socket import SHUT_RDWR
from threading import Lock


class ReplyCancelled(Exception):
    pass


class ReplyStream:
    def __init__(self, emit):
        self.emit = emit
        self.lock = Lock()
        self.cancelled = False
        self.socket = None

    def check(self) -> None:
        with self.lock:
            if self.cancelled:
                raise ReplyCancelled()

    def report(self, phase: str) -> None:
        self.check()
        self.emit(phase)

    def attach(self, socket) -> None:
        with self.lock:
            if self.cancelled:
                raise ReplyCancelled()
            self.socket = socket

    def cancel(self) -> None:
        with self.lock:
            self.cancelled = True
            if self.socket is not None:
                try:
                    self.socket.shutdown(SHUT_RDWR)
                except OSError:
                    pass


active_reply: ContextVar[ReplyStream | None] = ContextVar("active_reply", default=None)


def report(phase: str) -> None:
    if stream := active_reply.get():
        stream.report(phase)
