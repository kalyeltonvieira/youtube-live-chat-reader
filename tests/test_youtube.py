import pytest

from youtube_live_chat_reader import youtube
from youtube_live_chat_reader.youtube import extract_video_id, resolve_live_broadcast


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=abcdefghijk",
        "https://youtu.be/abcdefghijk",
        "https://youtube.com/live/abcdefghijk",
        "https://m.youtube.com/shorts/abcdefghijk",
        "abcdefghijk",
    ],
)
def test_extract_video_id(url: str) -> None:
    assert extract_video_id(url) == "abcdefghijk"


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/watch?v=abcdefghijk",
        "https://youtube.com/watch?v=bad",
        "",
    ],
)
def test_reject_invalid_video_url(url: str) -> None:
    with pytest.raises(ValueError):
        extract_video_id(url)


def test_api_key_is_sent_in_header_not_url(monkeypatch) -> None:
    monkeypatch.setenv("YOUTUBE_API_KEY", "test-secret")
    monkeypatch.delenv("YOUTUBE_ACCESS_TOKEN", raising=False)
    captured = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "items": [
                    {
                        "liveStreamingDetails": {"activeLiveChatId": "chat-123"},
                        "snippet": {
                            "title": "Test live",
                            "channelTitle": "Test channel",
                            "channelId": "channel-123",
                        },
                    }
                ]
            }

    def fake_get(url, *, params, headers, timeout):
        captured["url"] = url
        captured["params"] = params
        captured["headers"] = headers
        return FakeResponse()

    monkeypatch.setattr(youtube.httpx, "get", fake_get)
    broadcast = resolve_live_broadcast("https://www.youtube.com/watch?v=abcdefghijk")

    assert captured["headers"]["x-goog-api-key"] == "test-secret"
    assert "key" not in captured["params"]
    assert "test-secret" not in captured["url"]
    assert broadcast.live_chat_id == "chat-123"
