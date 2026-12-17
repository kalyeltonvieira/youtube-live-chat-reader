"""Resumable gRPC client for YouTube Live Chat's server-streaming RPC."""

from __future__ import annotations

import logging
import threading
from collections import deque
from collections.abc import Callable
from typing import Any

import grpc

from .protocol import decode_stream_list_response, encode_stream_list_request

LOGGER = logging.getLogger(__name__)
SERVICE_METHOD = "/youtube.api.v3.V3DataLiveChatMessageService/StreamList"


class LiveChatStream:
    """Maintain a resumable stream and deliver each unique text message."""

    def __init__(
        self, *, live_chat_id: str, credential: str, auth_kind: str,
        on_message: Callable[[dict[str, Any]], None],
        on_status: Callable[[str, str | None], None],
        stop_event: threading.Event, dedupe_limit: int = 20_000,
        include_recent_history: bool = False,
    ) -> None:
        self.live_chat_id = live_chat_id
        self.credential = credential
        self.auth_kind = auth_kind
        self.on_message = on_message
        self.on_status = on_status
        self.stop_event = stop_event
        self.dedupe_limit = max(100, dedupe_limit)
        self.include_recent_history = include_recent_history
        self._seen_order: deque[str] = deque()
        self._seen: set[str] = set()
        self._call: Any = None
        self._call_lock = threading.Lock()
        self._channel: grpc.Channel | None = None
        self._next_page_token: str | None = None

    def cancel(self) -> None:
        with self._call_lock:
            if self._call is not None:
                self._call.cancel()
        if self._channel is not None:
            self._channel.close()

    def _metadata(self) -> tuple[tuple[str, str], ...]:
        if self.auth_kind == "oauth":
            return (("authorization", f"Bearer {self.credential}"),)
        return (("x-goog-api-key", self.credential),)

    def _remember(self, message_id: str) -> bool:
        if not message_id:
            return True
        if message_id in self._seen:
            return False
        self._seen.add(message_id)
        self._seen_order.append(message_id)
        while len(self._seen_order) > self.dedupe_limit:
            self._seen.discard(self._seen_order.popleft())
        return True

    def run(self) -> None:
        self._channel = grpc.secure_channel(
            "dns:///youtube.googleapis.com:443",
            grpc.ssl_channel_credentials(),
            options=(
                ("grpc.keepalive_time_ms", 30_000),
                ("grpc.keepalive_timeout_ms", 10_000),
            ),
        )
        rpc = self._channel.unary_stream(
            SERVICE_METHOD, request_serializer=lambda value: value,
            response_deserializer=decode_stream_list_response,
        )
        backoff = 1.0
        first_response = self._next_page_token is None
        try:
            while not self.stop_event.is_set():
                request = encode_stream_list_request(self.live_chat_id, self._next_page_token)
                self.on_status("connecting", None)
                try:
                    call = rpc(request, metadata=self._metadata(), wait_for_ready=True)
                    with self._call_lock:
                        self._call = call
                    received = False
                    for response in call:
                        if self.stop_event.is_set():
                            break
                        received = True
                        # Reset backoff after a healthy response; only repeated failures grow it.
                        backoff = 1.0
                        self.on_status("connected", None)
                        if response.get("next_page_token"):
                            self._next_page_token = response["next_page_token"]
                        skip_history = first_response and not self.include_recent_history
                        first_response = False
                        if not skip_history:
                            for message in response.get("items", []):
                                text = str(message.get("text", "")).strip()
                                if text and self._remember(str(message.get("id", ""))):
                                    self.on_message(message)
                        if response.get("offline_at"):
                            self.on_status("ended", "A transmissão terminou.")
                            return
                    if self.stop_event.is_set():
                        break
                    self.on_status(
                        "reconnecting",
                        "O stream foi encerrado; tentando retomar pelo nextPageToken."
                        if received else "O stream terminou sem respostas; tentando reconectar.",
                    )
                except grpc.RpcError as exc:
                    if self.stop_event.is_set():
                        break
                    code = exc.code()
                    if code == grpc.StatusCode.FAILED_PRECONDITION:
                        self.on_status("ended", "O chat foi encerrado ou está desativado.")
                        return
                    if code in {grpc.StatusCode.NOT_FOUND, grpc.StatusCode.PERMISSION_DENIED}:
                        self.on_status("error", f"O YouTube recusou a conexão ({code.name}).")
                        return
                    LOGGER.warning("Falha gRPC: %s", code)
                    self.on_status("reconnecting", f"Falha temporária: {code.name}")
                except Exception as exc:
                    LOGGER.exception("Erro inesperado no leitor do chat")
                    self.on_status("reconnecting", f"Erro temporário: {type(exc).__name__}")
                finally:
                    with self._call_lock:
                        self._call = None
                if not self.stop_event.wait(backoff):
                    backoff = min(backoff * 2, 30.0)
        finally:
            if self._channel is not None:
                self._channel.close()
            if self.stop_event.is_set():
                self.on_status("stopped", None)
