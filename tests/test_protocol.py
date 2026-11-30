from youtube_live_chat_reader.protocol import (
    decode_live_chat_message,
    decode_stream_list_response,
    encode_stream_list_request,
    iter_fields,
)


def varint(value: int) -> bytes:
    result = bytearray()
    while value > 0x7F:
        result.append((value & 0x7F) | 0x80)
        value >>= 7
    result.append(value)
    return bytes(result)


def field(number: int, value: bytes) -> bytes:
    return varint((number << 3) | 2) + varint(len(value)) + value


def test_stream_request_contains_live_chat_and_parts() -> None:
    request = list(iter_fields(encode_stream_list_request("chat-id", "resume-token")))
    assert (1, 2, b"chat-id") in request
    assert (99, 2, b"resume-token") in request
    assert [value for number, wire, value in request if number == 100] == [
        b"id", b"snippet", b"authorDetails"
    ]


def test_decode_individual_text_message() -> None:
    text_details = field(1, b"Hello live!")
    snippet = varint(8) + varint(1) + field(19, text_details)
    author = field(103, b"Viewer")
    message = field(101, b"message-1") + field(2, snippet) + field(3, author)

    decoded = decode_live_chat_message(message)
    assert decoded["id"] == "message-1"
    assert decoded["text"] == "Hello live!"
    assert decoded["author"] == "Viewer"


def test_decode_stream_response_and_continuation_token() -> None:
    message = field(101, b"message-1") + field(2, field(19, field(1, b"Hi")))
    response = field(100602, b"next-token") + field(1007, message)

    decoded = decode_stream_list_response(response)
    assert decoded["next_page_token"] == "next-token"
    assert len(decoded["items"]) == 1
    assert decoded["items"][0]["text"] == "Hi"
