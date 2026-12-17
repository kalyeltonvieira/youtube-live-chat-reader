"""YouTube URL validation and public live metadata lookup."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

import httpx

API_BASE = "https://www.googleapis.com/youtube/v3"
VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")


class YouTubeLookupError(RuntimeError):
    """A YouTube API lookup failed or the video has no active live chat."""


@dataclass(frozen=True, slots=True)
class LiveBroadcast:
    video_id: str
    live_chat_id: str
    title: str
    channel_title: str
    channel_id: str


def extract_video_id(video_url: str) -> str:
    """Accept watch, live, shorts, embed, and youtu.be links."""
    if not isinstance(video_url, str) or not video_url.strip():
        raise ValueError("Informe o link da transmissão do YouTube.")
    raw = video_url.strip()
    if VIDEO_ID_PATTERN.fullmatch(raw):
        return raw

    candidate = raw if "://" in raw else f"https://{raw}"
    parsed = urlparse(candidate)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if host not in {"youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}:
        raise ValueError("Use um link youtube.com ou youtu.be.")

    if host == "youtu.be":
        video_id = parsed.path.strip("/").split("/")[0]
    elif parsed.path == "/watch":
        video_id = parse_qs(parsed.query).get("v", [""])[0]
    else:
        parts = [part for part in parsed.path.split("/") if part]
        video_id = parts[1] if len(parts) >= 2 and parts[0] in {
            "live", "shorts", "embed", "v"
        } else ""

    if not VIDEO_ID_PATTERN.fullmatch(video_id):
        raise ValueError("Não consegui identificar um ID de vídeo válido nesse link.")
    return video_id


def get_auth_config() -> tuple[str, str]:
    key = os.getenv("YOUTUBE_API_KEY", "").strip()
    token = os.getenv("YOUTUBE_ACCESS_TOKEN", "").strip()
    if key:
        return "api_key", key
    if token:
        return "oauth", token
    raise YouTubeLookupError(
        "Configure YOUTUBE_API_KEY ou YOUTUBE_ACCESS_TOKEN no ambiente do servidor MCP."
    )


def resolve_live_broadcast(video_url: str) -> LiveBroadcast:
    """Resolve a link to its active liveChatId with YouTube Data API v3."""
    video_id = extract_video_id(video_url)
    auth_kind, credential = get_auth_config()
    params = {"part": "snippet,liveStreamingDetails", "id": video_id}
    headers = {}
    if auth_kind == "api_key":
        # Keep API keys out of request URLs so HTTP logs cannot expose the credential.
        headers["x-goog-api-key"] = credential
    else:
        headers["Authorization"] = f"Bearer {credential}"

    try:
        response = httpx.get(
            f"{API_BASE}/videos",
            params=params,
            headers=headers,
            timeout=httpx.Timeout(15.0, connect=5.0),
        )
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPStatusError as exc:
        detail = ""
        try:
            detail = exc.response.json().get("error", {}).get("message", "")
        except (ValueError, AttributeError):
            pass
        raise YouTubeLookupError(
            f"YouTube API retornou HTTP {exc.response.status_code}. {detail}".strip()
        ) from exc
    except httpx.TimeoutException as exc:
        raise YouTubeLookupError("O YouTube demorou demais para responder.") from exc
    except httpx.RequestError as exc:
        raise YouTubeLookupError(
            f"Falha de comunicação com o YouTube ({type(exc).__name__})."
        ) from exc
    except ValueError as exc:
        raise YouTubeLookupError("O YouTube retornou uma resposta inválida.") from exc

    items = payload.get("items") or []
    if not items:
        raise YouTubeLookupError("Vídeo não encontrado ou indisponível.")
    item = items[0]
    live_chat_id = (item.get("liveStreamingDetails") or {}).get("activeLiveChatId")
    if not live_chat_id:
        raise YouTubeLookupError(
            "Esse vídeo não possui chat ao vivo ativo. Confira se a transmissão está no ar "
            "e se o chat está habilitado."
        )
    snippet = item.get("snippet") or {}
    return LiveBroadcast(
        video_id=video_id,
        live_chat_id=live_chat_id,
        title=snippet.get("title", "YouTube Live"),
        channel_title=snippet.get("channelTitle", ""),
        channel_id=snippet.get("channelId", ""),
    )
