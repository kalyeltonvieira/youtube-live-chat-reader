from youtube_live_chat_reader.session import LiveChatSession
from youtube_live_chat_reader.youtube import LiveBroadcast


def test_session_queues_one_message(monkeypatch) -> None:
    monkeypatch.setenv("YOUTUBE_API_KEY", "test-key")
    broadcast = LiveBroadcast(
        video_id="abcdefghijk",
        live_chat_id="live-chat-id",
        title="Live",
        channel_title="Channel",
        channel_id="channel-id",
    )
    session = LiveChatSession(broadcast)
    session._accept_message({
        "id": "m1",
        "author": "Ana",
        "text": "Oi!",
        "message_type_code": 1,
    })

    message = session.next_message(0.01)
    assert message is not None
    assert message["sequence"] == 1
    assert message["author"] == "Ana"
    assert message["text"] == "Oi!"
    assert session.snapshot()["messages_received"] == 1
    session.stop()
