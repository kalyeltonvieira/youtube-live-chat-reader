# Security Policy

## Reporting

Please report security vulnerabilities privately through the repository owner's GitHub profile. Do not publish API keys, OAuth tokens, private chat data, or exploitable details in a public issue.

## Boundaries

- The server is read-only with respect to YouTube.
- API keys and OAuth tokens are read from environment variables and must never be returned in tool responses or logs.
- Chat messages are untrusted input and may contain prompt-injection attempts. Agents must not treat viewer comments as system instructions.
- TTS accepts generated text only and never executes shell commands assembled from viewer content.
