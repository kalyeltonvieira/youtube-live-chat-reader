# Contributing

1. Open an issue before large changes.
2. Keep the YouTube integration read-only. Do not add chat-send, delete, or moderation methods.
3. Never commit API keys, OAuth tokens, .env files, or captured chat data.
4. Add tests for protocol parsing, URL validation, stream handling, or TTS behavior.
5. Run `ruff check .` and `pytest` before opening a pull request.
