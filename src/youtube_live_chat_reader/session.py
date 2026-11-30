"""Session lifecycle, FIFO queue, and deduplication."""

from __future__ import annotations

import logging
import os
import queue
import threading
from datetime import UTC, datetime
from typing import Any

from .stream import LiveChatStream
from .youtube import LiveBroadcast, get_auth_config, resolve_live_broadcast

LOGGER = logging.getLogger(__name__)


def _env_int(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return max(low, min(value, high))


class LiveChatSession:
    def __init__(self, broadcast: LiveBroadcast, include_recent_history: bool = False) -> None:
        self.broadcast = broadcast
        self.queue: queue.Queue[dict[str, Any]] = queue.Queue(
            maxsize=_env_int("YT_LIVE_CHAT_QUEUE_LIMIT", 2000, 100, 20_000)
        )
        self.stop_event = threading.Event()
        self.status = "starting"
        self.status_detail: str | None = None
        self.started_at = datetime.now(UTC).isoformat()
        self.last_message_at: str | None = None
        self.messages_received = 0
        self.messages_dropped = 0
        self.reconnect_count = 0
        self._sequence = 0
        self._status_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stream: LiveChatStream | None = None
        self._awaiting_reconnect = False
        auth_kind, credential = get_auth_config()
        self._stream = LiveChatStream(
            live_chat_id=broadcast.live_chat_id,
            credential=credential,
            auth_kind=auth_kind,
            on_message=self._accept_message,
            on_status=self._set_status,
            stop_event=self.stop_event,
            dedupe_limit=_env_int("YT_LIVE_CHAT_DEDUPE_LIMIT", 20_000, 100, 100_000),
            include_recent_history=include_recent_history,
        )

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run, name="youtube-live-chat-stream", daemon=True
        )
        self._thread.start()

    def _run(self) -> None:
        try:
            assert self._stream is not None
            self._stream.run()
        except Exception as exc:
            LOGGER.exception("Não foi possível manter a conexão com o chat")
            self._set_status("error", type(exc).__name__)

    def _set_status(self, status: str, detail: str | None) -> None:
        with self._status_lock:
            if status == "reconnecting":
                self._awaiting_reconnect = True
            elif status == "connected" and self._awaiting_reconnect:
                self.reconnect_count += 1
                self._awaiting_reconnect = False
            self.status, self.status_detail = status, detail

    def _accept_message(self, message: dict[str, Any]) -> None:
        self._sequence += 1
        received_at = datetime.now(UTC).isoformat()
        item = {
            "sequence": self._sequence,
            "id": message.get("id", ""),
            "author": message.get("author") or "Unknown viewer",
            "text": message.get("text", ""),
            "published_at": message.get("published_at", ""),
            "received_at": received_at,
            "message_type_code": message.get("message_type_code", 0),
            "author_channel_id": message.get("author_channel_id", ""),
            "author_channel_url": message.get("author_channel_url", ""),
            "profile_image_url": message.get("profile_image_url", ""),
            "is_verified": bool(message.get("is_verified", False)),
            "is_chat_owner": bool(message.get("is_chat_owner", False)),
            "is_chat_sponsor": bool(message.get("is_chat_sponsor", False)),
            "is_chat_moderator": bool(message.get("is_chat_moderator", False)),
            "amount_display_string": message.get("amount_display_string", ""),
        }
        try:
            self.queue.put_nowait(item)
        except queue.Full:
            try:
                self.queue.get_nowait()
            except queue.Empty:
                pass
            self.messages_dropped += 1
            self.queue.put_nowait(item)
        self.messages_received += 1
        self.last_message_at = received_at

    def next_message(self, timeout_seconds: float) -> dict[str, Any] | None:
        try:
            return self.queue.get(timeout=timeout_seconds)
        except queue.Empty:
            return None

    def snapshot(self) -> dict[str, Any]:
        with self._status_lock:
            status, detail, reconnects = (
                self.status, self.status_detail, self.reconnect_count
            )
        return {
            "status": status,
            "status_detail": detail,
            "video_id": self.broadcast.video_id,
            "video_url": f"https://www.youtube.com/watch?v={self.broadcast.video_id}",
            "title": self.broadcast.title,
            "channel_title": self.broadcast.channel_title,
            "live_chat_id": self.broadcast.live_chat_id,
            "started_at": self.started_at,
            "last_message_at": self.last_message_at,
            "messages_received": self.messages_received,
            "messages_waiting": self.queue.qsize(),
            "messages_dropped": self.messages_dropped,
            "reconnect_count": reconnects,
            "read_only": True,
        }

    def stop(self) -> None:
        self.stop_event.set()
        if self._stream is not None:
            self._stream.cancel()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3)
        if self.status not in {"ended", "error"}:
            self._set_status("stopped", None)


class LiveChatManager:
    """Manage at most one active broadcast per MCP server process."""

    def __init__(self) -> None:
        self._session: LiveChatSession | None = None
        self._lock = threading.RLock()

    def start(self, video_url: str, include_recent_history: bool = False) -> dict[str, Any]:
        broadcast = resolve_live_broadcast(video_url)
        with self._lock:
            if self._session is not None:
                current = self._session.snapshot()
                if current["video_id"] == broadcast.video_id and current["status"] not in {
                    "stopped", "ended", "error"
                }:
                    return {"already_running": True, **current}
                self._session.stop()
            session = LiveChatSession(broadcast, include_recent_history)
            self._session = session
            session.start()
            return {"already_running": False, **session.snapshot()}

    def _current(self) -> LiveChatSession:
        with self._lock:
            session = self._session
        if session is None:
            raise RuntimeError("Nenhuma live conectada. Chame start_live_chat primeiro.")
        return session

    def next_message(self, timeout_seconds: float) -> dict[str, Any] | None:
        return self._current().next_message(timeout_seconds)

    def status(self) -> dict[str, Any]:
        with self._lock:
            session = self._session
        return {"status": "idle", "read_only": True} if session is None else session.snapshot()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            session = self._session
        if session is None:
            return {"status": "idle", "stopped": False}
        session.stop()
        return {"stopped": True, **session.snapshot()}
