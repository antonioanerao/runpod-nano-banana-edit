import base64
import mimetypes
import os
import uuid
from pathlib import Path

import requests


SUPPORTED_IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}


def process(query: str, image_urls: list[str]) -> dict:
    api_key = os.getenv("GOOGLE_AISTUDIO_API_KEY", "").strip()
    timeout = int(os.getenv("GOOGLE_AISTUDIO_TIMEOUT_SECONDS", "120"))

    if not api_key:
        raise RuntimeError("GOOGLE_AISTUDIO_API_KEY não configurado")

    model = _normalize_model(
        os.getenv("GOOGLE_AISTUDIO_MODEL", "gemini-3.1-flash-image")
    )
    payload = build_payload(query=query, image_urls=image_urls, timeout=timeout)
    response = requests.post(
        _generate_content_url(model),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        json=payload,
        timeout=timeout,
    )
    raise_for_error(response)

    response_payload = response.json()
    output = _save_generated_image(response_payload)

    return {
        "model": model,
        "output": output,
        "text": _extract_text_parts(response_payload),
        "usageMetadata": response_payload.get("usageMetadata"),
    }


def build_payload(query: str, image_urls: list[str], timeout: int) -> dict:
    parts = [{"text": query}]
    parts.extend(
        _download_image_as_inline_data(url=image_url, timeout=timeout)
        for image_url in image_urls
    )

    return {
        "contents": [
            {
                "role": "user",
                "parts": parts,
            }
        ]
    }


def raise_for_error(response: requests.Response) -> None:
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        raise RuntimeError(
            f"Erro ao chamar Google AI Studio: HTTP {response.status_code} - {response.text}"
        ) from exc


def _download_image_as_inline_data(url: str, timeout: int) -> dict:
    max_bytes = int(os.getenv("GOOGLE_AISTUDIO_MAX_IMAGE_BYTES", "20000000"))
    response = requests.get(url, stream=True, timeout=timeout)
    raise_for_error(response)

    content = bytearray()
    for chunk in response.iter_content(chunk_size=1024 * 1024):
        if not chunk:
            continue
        content.extend(chunk)
        if len(content) > max_bytes:
            raise RuntimeError("Imagem excede o tamanho máximo permitido")
    if not content:
        raise RuntimeError("URL da imagem retornou conteúdo vazio")

    mime_type = _detect_mime_type(
        content_type=response.headers.get("Content-Type", ""),
        url=url,
        content=bytes(content),
    )
    if mime_type not in SUPPORTED_IMAGE_MIME_TYPES:
        raise RuntimeError(f"Tipo de imagem não suportado: {mime_type}")

    return {
        "inline_data": {
            "mime_type": mime_type,
            "data": base64.b64encode(content).decode("utf-8"),
        }
    }


def _detect_mime_type(content_type: str, url: str, content: bytes) -> str:
    mime_type = content_type.split(";")[0].strip().lower()
    if mime_type == "image/jpg":
        return "image/jpeg"
    if mime_type:
        return mime_type

    guessed, _ = mimetypes.guess_type(url)
    if guessed == "image/jpg":
        return "image/jpeg"
    if guessed:
        return guessed

    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp"

    return "application/octet-stream"


def _save_generated_image(payload: dict) -> dict:
    inline_data = _first_generated_inline_data(payload)
    image_data = inline_data.get("data")
    mime_type = inline_data.get("mime_type") or inline_data.get("mimeType")
    if not image_data:
        raise RuntimeError("Google AI Studio não retornou imagem")
    if not mime_type:
        mime_type = "image/png"

    extension = _extension_for_mime_type(mime_type)
    filename = f"{uuid.uuid4().hex}{extension}"
    output_dir = _output_dir()
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / filename
    output_path.write_bytes(base64.b64decode(image_data))

    return {
        "result": _public_image_url(filename),
        "path": str(output_path),
        "mime_type": mime_type,
    }


def _first_generated_inline_data(payload: dict) -> dict:
    candidates = payload.get("candidates") or []
    for candidate in candidates:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            inline_data = part.get("inline_data") or part.get("inlineData")
            if inline_data:
                return inline_data
    raise RuntimeError("Google AI Studio não retornou imagem")


def _extract_text_parts(payload: dict) -> list[str]:
    texts: list[str] = []
    for candidate in payload.get("candidates") or []:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            text = part.get("text")
            if text:
                texts.append(text)
    return texts


def _extension_for_mime_type(mime_type: str) -> str:
    if mime_type == "image/jpeg":
        return ".jpg"
    if mime_type == "image/webp":
        return ".webp"
    return ".png"


def _output_dir() -> Path:
    return Path(
        os.getenv("UPLOAD_DIR")
        or os.getenv("SHARED_UPLOADS")
        or "/shared_uploads"
    )


def _public_image_url(filename: str) -> str:
    base_url = os.getenv("PUBLIC_UPLOAD_BASE_URL", "").strip().rstrip("/")
    if base_url:
        return f"{base_url}/{filename}"
    return f"/download/{filename}"


def _generate_content_url(model: str) -> str:
    base_url = os.getenv(
        "GOOGLE_AISTUDIO_BASE_URL",
        "https://generativelanguage.googleapis.com",
    ).rstrip("/")
    api_version = os.getenv("GOOGLE_AISTUDIO_API_VERSION", "v1beta").strip()
    return f"{base_url}/{api_version}/models/{model}:generateContent"


def _normalize_model(model: str) -> str:
    normalized = model.strip()
    if normalized.startswith("google/"):
        normalized = normalized[len("google/"):]
    return normalized
