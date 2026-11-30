import pytest

from youtube_live_chat_reader.youtube import extract_video_id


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
