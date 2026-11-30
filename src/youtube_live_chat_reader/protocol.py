"""Minimal Protobuf codec for YouTube LiveChatMessages.StreamList."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any


class ProtobufDecodeError(ValueError):
    """Raised for malformed or truncated protobuf data."""


def _encode_varint(value: int) -> bytes:
    if value < 0:
        raise ValueError("protobuf varints must be non-negative")
    result = bytearray()
    while value > 0x7F:
        result.append((value & 0x7F) | 0x80)
        value >>= 7
    result.append(value)
    return bytes(result)


def _encode_string(field_number: int, value: str) -> bytes:
    raw = value.encode("utf-8")
    return (
        _encode_varint((field_number << 3) | 2)
        + _encode_varint(len(raw))
        + raw
    )


def encode_stream_list_request(live_chat_id: str, page_token: str | None = None) -> bytes:
    """Encode a StreamList request using the documented protobuf field numbers."""
    payload = bytearray()
    payload.extend(_encode_string(1, live_chat_id))
    if page_token:
        payload.extend(_encode_string(99, page_token))
    for part in ("id", "snippet", "authorDetails"):
        payload.extend(_encode_string(100, part))
    return bytes(payload)


def _read_varint(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, offset
        shift += 7
        if shift >= 70:
            raise ProtobufDecodeError("varint is too long")
    raise ProtobufDecodeError("truncated varint")


def iter_fields(data: bytes) -> Iterator[tuple[int, int, int | bytes]]:
    """Yield (field number, wire type, value), skipping unknown fields safely."""
    offset = 0
    while offset < len(data):
        tag, offset = _read_varint(data, offset)
        number, wire = tag >> 3, tag & 7
        if number == 0:
            raise ProtobufDecodeError("field number zero is invalid")
        if wire == 0:
            value, offset = _read_varint(data, offset)
        elif wire == 1:
            end = offset + 8
            if end > len(data):
                raise ProtobufDecodeError("truncated fixed64")
            value, offset = data[offset:end], end
        elif wire == 2:
            length, offset = _read_varint(data, offset)
            end = offset + length
            if end > len(data):
                raise ProtobufDecodeError("truncated length-delimited field")
            value, offset = data[offset:end], end
        elif wire == 5:
            end = offset + 4
            if end > len(data):
                raise ProtobufDecodeError("truncated fixed32")
            value, offset = data[offset:end], end
        else:
            raise ProtobufDecodeError(f"unsupported wire type: {wire}")
        yield number, wire, value


def _text(value: int | bytes) -> str:
    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else ""


def _nested(value: int | bytes) -> bytes:
    return value if isinstance(value, bytes) else b""


def _decode_author(data: bytes) -> dict[str, Any]:
    result: dict[str, Any] = {
        "channel_id": "", "channel_url": "", "display_name": "",
        "profile_image_url": "", "is_verified": False, "is_chat_owner": False,
        "is_chat_sponsor": False, "is_chat_moderator": False,
    }
    strings = {10101: "channel_id", 102: "channel_url", 103: "display_name",
               104: "profile_image_url"}
    booleans = {4: "is_verified", 5: "is_chat_owner", 6: "is_chat_sponsor",
                7: "is_chat_moderator"}
    for number, wire, value in iter_fields(data):
        if number in strings and wire == 2:
            result[strings[number]] = _text(value)
        elif number in booleans and wire == 0:
            result[booleans[number]] = bool(value)
    return result


def _decode_text_details(data: bytes) -> str:
    for number, wire, value in iter_fields(data):
        if number == 1 and wire == 2:
            return _text(value)
    return ""


def _decode_snippet(data: bytes) -> dict[str, Any]:
    result: dict[str, Any] = {
        "type_code": 0, "published_at": "", "display_message": "",
        "text": "", "amount_display_string": "",
    }
    for number, wire, value in iter_fields(data):
        if number == 1 and wire == 0:
            result["type_code"] = int(value)
        elif number == 4 and wire == 2:
            result["published_at"] = _text(value)
        elif number == 16 and wire == 2:
            result["display_message"] = _text(value)
        elif number == 19 and wire == 2:
            result["text"] = _decode_text_details(_nested(value))
        elif number == 27 and wire == 2:
            for sub_number, sub_wire, sub_value in iter_fields(_nested(value)):
                if sub_number == 4 and sub_wire == 2:
                    result["text"] = _text(sub_value)
                elif sub_number == 3 and sub_wire == 2:
                    result["amount_display_string"] = _text(sub_value)
        elif number == 30 and wire == 2:
            for sub_number, sub_wire, sub_value in iter_fields(_nested(value)):
                if sub_number == 3 and sub_wire == 2:
                    result["text"] = _text(sub_value)
    return result


def decode_live_chat_message(data: bytes) -> dict[str, Any]:
    """Decode the text, author, ID, and public author flags from a chat message."""
    message_id = ""
    snippet: dict[str, Any] = {}
    author: dict[str, Any] = {}
    for number, wire, value in iter_fields(data):
        if number == 101 and wire == 2:
            message_id = _text(value)
        elif number == 2 and wire == 2:
            snippet = _decode_snippet(_nested(value))
        elif number == 3 and wire == 2:
            author = _decode_author(_nested(value))
    return {
        "id": message_id,
        "text": snippet.get("text") or snippet.get("display_message") or "",
        "message_type_code": snippet.get("type_code", 0),
        "published_at": snippet.get("published_at", ""),
        "author": author.get("display_name") or "Unknown viewer",
        "author_channel_id": author.get("channel_id", ""),
        "author_channel_url": author.get("channel_url", ""),
        "profile_image_url": author.get("profile_image_url", ""),
        "is_verified": author.get("is_verified", False),
        "is_chat_owner": author.get("is_chat_owner", False),
        "is_chat_sponsor": author.get("is_chat_sponsor", False),
        "is_chat_moderator": author.get("is_chat_moderator", False),
        "amount_display_string": snippet.get("amount_display_string", ""),
    }


def decode_stream_list_response(data: bytes) -> dict[str, Any]:
    """Decode continuation token, offline marker, and messages from a stream response."""
    result: dict[str, Any] = {"next_page_token": "", "offline_at": "", "items": []}
    for number, wire, value in iter_fields(data):
        if number == 100602 and wire == 2:
            result["next_page_token"] = _text(value)
        elif number == 2 and wire == 2:
            result["offline_at"] = _text(value)
        elif number == 1007 and wire == 2:
            result["items"].append(decode_live_chat_message(_nested(value)))
    return result
