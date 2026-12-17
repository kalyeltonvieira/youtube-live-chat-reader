def test_mcp_server_module_imports() -> None:
    from youtube_live_chat_reader import server

    assert callable(server.main)
    assert server.mcp is not None
