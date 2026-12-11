"""Generate node for any OpenAI-compatible /chat/completions endpoint.

Lets the Director's two passes run on a remote or out-of-process server
(LM Studio, llama.cpp server, vLLM, Ollama, oMLX, OpenRouter, OpenAI, ...)
instead of loading GGUFs inside ComfyUI. Standard library only.

API keys are never stored in the workflow: the node reads the key from the
environment variable named in ``api_key_env``, so shared workflow JSON and
PNG metadata stay clean.
"""

import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request

import numpy as np

_THINK_BLOCK = re.compile(r"<think>(.*?)</think>", re.DOTALL | re.IGNORECASE)
_RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
_MAX_SEED = 2**31 - 1


def _first(value, default=None):
    """INPUT_IS_LIST delivers every input as a list; unwrap scalars."""
    if isinstance(value, list):
        return value[0] if value else default
    return default if value is None else value


def _iter_images(images):
    """Yield one HxWxC float array per list entry.

    The Request Builder's list is positional: entry N is Picture N (then any
    continuity frames), and the prompt refers to images by that position.
    Flattening a multi-frame batch would shift every later reference, so a
    batch of more than one frame is rejected instead of guessed at.
    """
    for position, item in enumerate(images or [], start=1):
        if item is None:
            continue
        arr = (
            item.detach().cpu().numpy() if hasattr(item, "detach") else np.asarray(item)
        )
        if arr.ndim == 3:
            arr = arr[None]
        if arr.ndim != 4 or arr.shape[0] != 1:
            frames = arr.shape[0] if arr.ndim == 4 else "?"
            raise ValueError(
                f"H3 Director OpenAI Generate: image #{position} is a batch of {frames} "
                "frames. Each Picture input must carry exactly one image, otherwise later "
                "references shift position. Select a single frame (e.g. ImageFromBatch) "
                "before the Request Builder."
            )
        yield arr[0]


def _image_part(frame, fmt="JPEG"):
    from PIL import Image

    pixels = np.clip(np.asarray(frame, dtype=np.float32) * 255.0, 0, 255).astype(
        np.uint8
    )
    if pixels.shape[-1] == 4:
        pixels = pixels[..., :3]
    elif pixels.shape[-1] == 1:
        pixels = np.repeat(pixels, 3, axis=-1)
    buf = io.BytesIO()
    Image.fromarray(pixels, "RGB").save(buf, format=fmt, quality=95)
    mime = "image/png" if fmt == "PNG" else "image/jpeg"
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}}


def build_messages(system, prompt, images=None, image_format="JPEG"):
    messages = []
    if str(system or "").strip():
        messages.append({"role": "system", "content": str(system)})
    parts = [_image_part(f, image_format) for f in _iter_images(images)]
    if parts:
        content = [{"type": "text", "text": str(prompt or "")}] + parts
    else:
        content = str(prompt or "")
    messages.append({"role": "user", "content": content})
    return messages


def split_thinking(message):
    """Return (response, thinking) across the common reasoning conventions."""
    content = message.get("content") or ""
    if isinstance(content, list):  # some servers return content parts
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    thinking = message.get("reasoning_content") or message.get("reasoning") or ""
    if not isinstance(thinking, str):
        thinking = json.dumps(thinking, ensure_ascii=False)
    inline = _THINK_BLOCK.findall(content)
    if inline:
        content = _THINK_BLOCK.sub("", content)
        thinking = "\n".join(filter(None, [thinking, *[t.strip() for t in inline]]))
    elif "</think>" in content.lower():  # template already opened <think>
        idx = content.lower().rindex("</think>")
        thinking = "\n".join(filter(None, [thinking, content[:idx].strip()]))
        content = content[idx + len("</think>") :]
    unfinished = content.lower().find("<think>")
    if unfinished >= 0:
        thinking = "\n".join(filter(None, [thinking, content[unfinished + len("<think>"):].strip()]))
        content = content[:unfinished]
    return content.strip(), thinking.strip()


def chat_url(base_url):
    base = str(base_url or "").strip().rstrip("/")
    if not base:
        raise ValueError("base_url is empty (e.g. http://localhost:1234/v1)")
    return base if base.endswith("/chat/completions") else base + "/chat/completions"


def post_json(url, payload, headers, timeout, retries=2):
    body = json.dumps(payload).encode("utf-8")
    last_error = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:2000]
            last_error = RuntimeError(f"HTTP {e.code} from {url}: {detail}")
            if e.code not in _RETRY_STATUS:
                raise last_error from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last_error = RuntimeError(f"Cannot reach {url}: {getattr(e, 'reason', e)}")
        if attempt < retries:
            time.sleep(2 * (attempt + 1))
    raise last_error


class H3DirectorOpenAIGenerate:
    """Drop-in Generate #1/#2 for any OpenAI-compatible chat endpoint."""

    CATEGORY = "obvpm/director"
    FUNCTION = "generate"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("response", "thinking", "raw_json")
    # Request Builder emits llm_images as a ComfyUI list (mixed sizes); take
    # the whole list in one call instead of one LLM call per picture.
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "system": ("STRING", {"forceInput": True}),
                "prompt": ("STRING", {"forceInput": True}),
                "base_url": (
                    "STRING",
                    {
                        "default": "http://localhost:1234/v1",
                        "tooltip": "OpenAI-compatible base URL. LM Studio: http://<host>:1234/v1 · "
                        "Ollama: http://<host>:11434/v1 · OpenRouter: https://openrouter.ai/api/v1",
                    },
                ),
                "model": (
                    "STRING",
                    {
                        "default": "",
                        "tooltip": "Model id exactly as the server lists it (GET /v1/models). "
                        "Pass #1 needs a vision-capable model.",
                    },
                ),
                "api_key_env": (
                    "STRING",
                    {
                        "default": "",
                        "tooltip": "NAME of an environment variable holding the API key (e.g. OPENROUTER_API_KEY). "
                        "Leave empty for local servers. The key itself is never saved in the workflow.",
                    },
                ),
                "max_tokens": ("INT", {"default": 4096, "min": 1, "max": 262144}),
                "temperature": (
                    "FLOAT",
                    {"default": 0.5, "min": 0.0, "max": 2.0, "step": 0.05},
                ),
                "seed": (
                    "INT",
                    {
                        "default": 42,
                        "min": -1,
                        "max": _MAX_SEED,
                        "control_after_generate": True,
                        "tooltip": "-1 omits the seed from the request.",
                    },
                ),
                "timeout_seconds": ("INT", {"default": 600, "min": 10, "max": 7200}),
            },
            "optional": {
                "images": ("IMAGE",),
                "extra_body": (
                    "STRING",
                    {
                        "default": "{}",
                        "multiline": True,
                        "tooltip": "JSON merged into the request body for server-specific options, e.g. "
                        '{"top_p": 0.9} · {"reasoning": {"enabled": false}} (OpenRouter) · '
                        '{"chat_template_kwargs": {"enable_thinking": false}} (vLLM/llama.cpp)',
                    },
                ),
            },
        }

    def generate(
        self,
        system,
        prompt,
        base_url,
        model,
        api_key_env,
        max_tokens,
        temperature,
        seed,
        timeout_seconds,
        images=None,
        extra_body=None,
    ):
        system, prompt = _first(system, ""), _first(prompt, "")
        base_url, model = _first(base_url, ""), str(_first(model, "")).strip()
        api_key_env = str(_first(api_key_env, "")).strip()
        max_tokens, temperature = (
            int(_first(max_tokens, 4096)),
            float(_first(temperature, 0.5)),
        )
        seed, timeout_seconds = int(_first(seed, -1)), int(_first(timeout_seconds, 600))
        extra_raw = str(_first(extra_body, "") or "").strip()

        if not model:
            raise ValueError(
                "H3 Director OpenAI Generate: set 'model' (see GET <base_url>/models)."
            )

        payload = {
            "model": model,
            "messages": build_messages(system, prompt, images),
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if seed >= 0:
            payload["seed"] = seed
        if extra_raw and extra_raw != "{}":
            try:
                extra = json.loads(extra_raw)
            except json.JSONDecodeError as e:
                raise ValueError(f"extra_body is not valid JSON: {e}") from None
            if not isinstance(extra, dict):
                raise ValueError("extra_body must be a JSON object")
            payload.update(extra)

        headers = {"Content-Type": "application/json"}
        if api_key_env:
            key = os.environ.get(api_key_env, "").strip()
            if not key:
                raise ValueError(
                    f"Environment variable {api_key_env} is empty or not set in ComfyUI's environment."
                )
            headers["Authorization"] = f"Bearer {key}"

        data = post_json(chat_url(base_url), payload, headers, timeout_seconds)
        if data.get("error"):
            raise RuntimeError(f"Endpoint error: {json.dumps(data['error'])[:2000]}")
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(
                f"Endpoint returned no choices: {json.dumps(data)[:2000]}"
            )
        response, thinking = split_thinking(choices[0].get("message") or {})
        if not response:
            reason = choices[0].get("finish_reason")
            raise RuntimeError(
                f"Empty response (finish_reason={reason}). If the model spent its budget "
                "thinking, raise max_tokens or disable reasoning via extra_body."
            )
        return (response, thinking, json.dumps(data, ensure_ascii=False, indent=2))
