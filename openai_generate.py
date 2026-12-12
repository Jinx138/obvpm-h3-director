"""OpenAI-compatible Generate backend.

Adapted from lludlow's PR #3 (c3fe5cef4f19354efb2ca81a760c32aa8e4e0892),
https://github.com/Jinx138/obvpm-h3-director/pull/3 (MIT).
Maintainer adaptation for v0.7.0 bundled workspaces and HTTP safeguards.
"""
import base64
import io
import json
import os
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

import numpy as np

_THINK_BLOCK = re.compile(r"<think>(.*?)</think>", re.DOTALL | re.IGNORECASE)
_MAX_SEED = 2**31 - 1
_RESERVED = {"model", "messages", "stream", "seed", "temperature", "max_tokens", "n"}
_KEY_NAME = re.compile(r"OBVPM_DIRECTOR_API_KEY(?:_[A-Z0-9]+)*\Z")


def _first(value, default=None):
    """ComfyUI INPUT_IS_LIST supplies scalar inputs as singleton lists."""
    if isinstance(value, list):
        if len(value) > 1:
            raise ValueError("Generate expects one scalar request, not a list of prompts or settings.")
        return value[0] if value else default
    return default if value is None else value


def _iter_images(images):
    """One picture entry = one image. Preserve position and mixed resolutions."""
    for position, item in enumerate(images if images is not None else [], 1):
        if item is None:
            raise ValueError(f"Image #{position} is empty; refusing to shift later references.")
        shape = getattr(item, 'shape', ())
        if len(shape) == 4 and shape[0] != 1:
            raise ValueError(f"image #{position} is a batch of {shape[0]} frames. Select one frame before the Request Builder.")
        arr = item.detach().cpu().float().numpy() if hasattr(item, 'detach') else np.asarray(item)
        if arr.ndim == 3:
            arr = arr[None]
        if arr.ndim != 4 or arr.shape[0] != 1 or min(arr.shape[1:3]) < 1 or arr.shape[-1] not in (1, 3, 4):
            raise ValueError(f"Invalid image #{position}: expected one HWC image with 1, 3 or 4 channels.")
        yield arr[0]


def _image_part(frame):
    from PIL import Image
    pixels = np.clip(np.asarray(frame, dtype=np.float32) * 255, 0, 255).astype(np.uint8)
    if pixels.shape[-1] == 4:
        pixels = pixels[..., :3]
    elif pixels.shape[-1] == 1:
        pixels = np.repeat(pixels, 3, axis=-1)
    buf = io.BytesIO()
    Image.fromarray(pixels, 'RGB').save(buf, format='JPEG', quality=95)
    data = base64.b64encode(buf.getvalue()).decode('ascii')
    return {'type': 'image_url', 'image_url': {'url': f'data:image/jpeg;base64,{data}'}}


def build_messages(system, prompt, images=None):
    messages = []
    if str(system or '').strip():
        messages.append({'role': 'system', 'content': str(system)})
    parts = [_image_part(f) for f in _iter_images(images)]
    content = [{'type': 'text', 'text': str(prompt or '')}] + parts if parts else str(prompt or '')
    messages.append({'role': 'user', 'content': content})
    return messages


def split_thinking(message):
    content = message.get('content') or ''
    if isinstance(content, list):
        content = ''.join(str(p.get('text') or '') for p in content if isinstance(p, dict))
    if not isinstance(content, str):
        raise RuntimeError('Endpoint returned unsupported message.content.')
    thinking = message.get('reasoning_content') or message.get('reasoning') or ''
    if not isinstance(thinking, str):
        thinking = json.dumps(thinking, ensure_ascii=False)
    inline = _THINK_BLOCK.findall(content)
    if inline:
        content = _THINK_BLOCK.sub('', content)
        thinking = '\n'.join(filter(None, [thinking, *[t.strip() for t in inline]]))
    elif '</think>' in content.lower():
        idx = content.lower().rindex('</think>')
        thinking = '\n'.join(filter(None, [thinking, content[:idx].strip()]))
        content = content[idx+len('</think>'):]
    # Never hand an unterminated reasoning block to the Director parser.
    if '<think>' in content.lower() or '</think>' in content.lower():
        raise RuntimeError('Unterminated or malformed thinking block; increase output budget or disable thinking.')
    return content.strip(), thinking.strip()


def _url_parts(url):
    p = urlsplit(str(url or '').strip())
    if p.scheme not in ('http', 'https') or not p.hostname or p.username is not None or p.password is not None or p.query or p.fragment:
        raise ValueError('Use an HTTP(S) base_url without embedded credentials, query or fragment (e.g. http://localhost:1234/v1).')
    try:
        port = p.port
    except ValueError as exc:
        raise ValueError('Invalid base_url port.') from exc
    host = p.hostname.lower()
    if ':' in host:
        host = '[' + host + ']'
    default_port = 443 if p.scheme == 'https' else 80
    origin = f'{p.scheme}://{host}' + (f':{port}' if port is not None and port != default_port else '')
    return p, origin


def chat_url(base_url):
    p, origin = _url_parts(base_url)
    path = p.path.rstrip('/')
    return origin + (path if path.endswith('/chat/completions') else path + '/chat/completions')


def auth_headers(url, name):
    headers = {'Content-Type': 'application/json'}
    if not name:
        return headers
    if not _KEY_NAME.fullmatch(name) or name.endswith('_ORIGIN'):
        raise ValueError('Use a dedicated OBVPM_DIRECTOR_API_KEY or OBVPM_DIRECTOR_API_KEY_PROVIDER environment variable.')
    p, origin = _url_parts(url)
    if p.scheme != 'https' and p.hostname not in ('localhost', '127.0.0.1', '::1'):
        raise ValueError('Authenticated remote endpoints require HTTPS; HTTP credentials are allowed only on loopback.')
    allowed = os.environ.get(name + '_ORIGIN', '').strip()
    if not allowed:
        raise ValueError(f'Set {name}_ORIGIN in the ComfyUI environment to the trusted endpoint origin.')
    allowed_p, allowed_origin = _url_parts(allowed)
    if allowed_p.path not in ('', '/') or origin != allowed_origin:
        raise ValueError(f'Endpoint origin does not match {name}_ORIGIN; no credentials sent.')
    key = os.environ.get(name, '').strip()
    if not key:
        raise ValueError(f'Environment variable {name} is empty or not set.')
    headers['Authorization'] = f'Bearer {key}'
    return headers


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post_json(url, payload, headers, timeout):
    # No automatic retries: a timed-out POST may have completed or been billed.
    # No redirects: never silently forward reference data or credentials.
    opener = urllib.request.build_opener(_NoRedirect())
    request = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
    try:
        with opener.open(request, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        # Do not echo arbitrary server text, which could contain private prompts or credentials.
        raise RuntimeError(f'Endpoint returned HTTP {exc.code}. Check model, URL, credentials and server logs.') from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise RuntimeError(f'OpenAI-compatible endpoint unavailable or timed out ({type(exc).__name__}). Check server before retrying.') from None
    except (ValueError, UnicodeError) as exc:
        raise RuntimeError('Endpoint did not return valid JSON. Check that the chat/completions endpoint supports non-streaming requests.') from None


class H3DirectorOpenAIGenerate:
    CATEGORY = 'obvpm/director'
    DESCRIPTION = 'Optional HTTP inference backend for the two Director passes. Sends prompts and reference images to the configured endpoint; use trusted workflows and servers only.'
    FUNCTION = 'generate'
    RETURN_TYPES = ('STRING', 'STRING', 'STRING')
    RETURN_NAMES = ('response', 'thinking', 'raw_json')
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {
            'system': ('STRING', {'forceInput': True}),
            'prompt': ('STRING', {'forceInput': True}),
            'base_url': ('STRING', {'default': 'http://localhost:1234/v1', 'tooltip': 'Trusted OpenAI-compatible endpoint including /v1. Reference images and prompts are sent to this server.'}),
            'model': ('STRING', {'default': '', 'tooltip': 'Exact model ID from GET /v1/models. Generate #1 requires a vision-capable model.'}),
            'api_key_env': ('STRING', {'default': '', 'tooltip': 'Dedicated OBVPM_DIRECTOR_API_KEY[_PROVIDER] variable name, not a key. Set the companion _ORIGIN variable in ComfyUI environment. Leave blank for unauthenticated local servers.'}),
            'max_tokens': ('INT', {'default': 4096, 'min': 1, 'max': 262144}),
            'temperature': ('FLOAT', {'default': .5, 'min': 0., 'max': 2., 'step': .05}),
            'seed': ('INT', {'default': 42, 'min': -1, 'max': _MAX_SEED, 'control_after_generate': True, 'tooltip': '-1 omits the seed; server support varies.'}),
            'timeout_seconds': ('INT', {'default': 600, 'min': 10, 'max': 7200}),
        }, 'optional': {
            'images': ('IMAGE',),
            'extra_body': ('STRING', {'default': '{}', 'multiline': True, 'tooltip': 'Additional provider options (e.g. top_p or chat_template_kwargs). Core request fields are protected. Configure thinking per model/server.'}),
        }}

    def generate(self, system, prompt, base_url, model, api_key_env, max_tokens,
                 temperature, seed, timeout_seconds, images=None, extra_body=None):
        model = str(_first(model, '')).strip()
        if not model:
            raise ValueError('Set model to the exact server model ID (GET /v1/models).')
        url = chat_url(_first(base_url, ''))
        headers = auth_headers(url, str(_first(api_key_env, '')).strip())
        seed = int(_first(seed, -1))
        payload = {'model': model, 'messages': build_messages(_first(system, ''), _first(prompt, ''), images),
                   'max_tokens': int(_first(max_tokens, 4096)), 'temperature': float(_first(temperature, .5)), 'stream': False}
        if seed >= 0:
            payload['seed'] = seed
        extra = str(_first(extra_body, '') or '').strip()
        if extra:
            try:
                extra = json.loads(extra)
            except json.JSONDecodeError as exc:
                raise ValueError('extra_body is not valid JSON.') from exc
            if not isinstance(extra, dict):
                raise ValueError('extra_body must be a JSON object.')
            blocked = _RESERVED.intersection(extra)
            if blocked:
                raise ValueError('extra_body cannot override: ' + ', '.join(sorted(blocked)))
            # Some OpenAI-compatible endpoints use the newer output limit field.
            if 'max_completion_tokens' in extra:
                payload.pop('max_tokens')
            payload.update(extra)
        data = post_json(url, payload, headers, int(_first(timeout_seconds, 600)))
        if not isinstance(data, dict) or data.get('error'):
            raise RuntimeError('Endpoint returned an error or unsupported response. Check server logs.')
        choices = data.get('choices') or []
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise RuntimeError('Endpoint returned no usable choices.')
        choice = choices[0]
        reason = choice.get('finish_reason')
        if reason in ('length', 'content_filter', 'tool_calls', 'function_call'):
            raise RuntimeError(f'Unusable completion (finish_reason={reason}); check output budget, thinking or server settings.')
        message = choice.get('message') or {}
        if not isinstance(message, dict):
            raise RuntimeError('Endpoint returned an unsupported message.')
        response, thinking = split_thinking(message)
        if not response:
            raise RuntimeError('Empty response; check output budget, thinking and server settings.')
        return response, thinking, json.dumps(data, ensure_ascii=False, indent=2)
