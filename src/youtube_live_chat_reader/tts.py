"""Optional local text-to-speech output; this module never writes to YouTube."""

from __future__ import annotations

import base64
import os
import platform
import shutil
import subprocess
import threading

_LOCK = threading.Lock()
_MAX_LENGTH = 700


class SpeechError(RuntimeError):
    """Local speech synthesis is unavailable or failed."""


def speak_text(text: str) -> str:
    cleaned = " ".join(str(text).split())
    if not cleaned:
        raise ValueError("O texto para falar está vazio.")
    if len(cleaned) > _MAX_LENGTH:
        raise ValueError(f"O texto excede o limite de {_MAX_LENGTH} caracteres.")

    with _LOCK:
        system = platform.system()
        if system == "Windows":
            return _speak_windows(cleaned)
        if system == "Darwin":
            executable = shutil.which("say")
            if not executable:
                raise SpeechError("O comando 'say' do macOS não está disponível.")
            _run([executable, cleaned])
            return "Texto reproduzido pela voz padrão do macOS."
        return _speak_linux(cleaned)


def _run(args: list[str], env: dict[str, str] | None = None) -> None:
    try:
        subprocess.run(
            args, check=True, capture_output=True, text=True, timeout=90, env=env
        )
    except FileNotFoundError as exc:
        raise SpeechError(f"Executável de voz não encontrado: {args[0]}") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip()[-300:]
        raise SpeechError(f"Falha na síntese de voz: {detail}") from exc
    except subprocess.TimeoutExpired as exc:
        raise SpeechError("A reprodução de voz excedeu 90 segundos.") from exc


def _speak_windows(text: str) -> str:
    encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$t=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String("
        "$env:YT_LIVE_CHAT_TEXT_B64)); "
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$v=$s.GetInstalledVoices() | Where-Object "
        "{ $_.VoiceInfo.Culture.Name -eq 'pt-BR' } | Select-Object -First 1; "
        "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; $s.Speak($t); $s.Dispose()"
    )
    env = os.environ.copy()
    env["YT_LIVE_CHAT_TEXT_B64"] = encoded
    _run(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script], env)
    return "Texto reproduzido pela voz instalada no Windows (prioridade pt-BR)."


def _speak_linux(text: str) -> str:
    executable = shutil.which("espeak-ng") or shutil.which("espeak")
    if executable:
        _run([executable, "-v", "pt-br", text])
        return "Texto reproduzido pelo eSpeak (pt-br)."
    executable = shutil.which("spd-say")
    if executable:
        _run([executable, text])
        return "Texto reproduzido pelo Speech Dispatcher."
    raise SpeechError(
        "Nenhum mecanismo de voz encontrado. Instale espeak-ng e uma voz pt-br."
    )
