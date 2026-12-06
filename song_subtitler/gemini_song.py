"""Send one structured request for the WatchZekal lyric workflow."""

import json
import re
import urllib.error
import urllib.request

DEFAULT_MODEL = "gemini-4-argon"
THINKING_LEVEL = "MEDIUM"
THINKING_LEVELS = (THINKING_LEVEL, "HIGH")
MAX_INLINE_REQUEST_BYTES = 20_000_000
HOST = "https://generativelanguage.googleapis.com"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def generate_json(parts, *, instruction, schema, model, key, max_tokens, timeout=150,
                  thinking_level=THINKING_LEVEL):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,100}", model):
        raise ValueError("Invalid Gemini model ID")
    level = thinking_level.upper()
    if level not in THINKING_LEVELS:
        raise ValueError(f"Unsupported thinking level: {thinking_level}")
    body = {
        "systemInstruction": {"parts": [{"text": instruction}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "thinkingConfig": {"thinkingLevel": level},
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
        },
    }
    wire = json.dumps(body, ensure_ascii=False).encode("utf-8")
    if len(wire) > MAX_INLINE_REQUEST_BYTES:
        raise ValueError("Gemini inline request exceeds 20 MB. Use a smaller local copy of the full recording.")
    request = urllib.request.Request(
        f"{HOST}/v1beta/models/{model}:generateContent",
        data=wire,
        method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Gemini returned HTTP {error.code}; no automatic retry or fallback") from None

    candidates = result.get("candidates") or []
    if not candidates or candidates[0].get("finishReason") != "STOP":
        raise RuntimeError("Gemini did not return a complete response; nothing written")
    content = candidates[0].get("content", {}).get("parts", [])
    output = "".join(part.get("text", "") for part in content if not part.get("thought"))
    return json.loads(output), result.get("usageMetadata", {})
