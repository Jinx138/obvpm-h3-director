"""Conservative, opt-in Director-side image profiles. No model loads or GPU eviction.

Pixel caps are not backend vision token limits. The Adaptive thresholds are
policy heuristics, not an allocation predictor or an OOM guarantee.
"""
import ipaddress
import json
import re
import subprocess
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

ENVIRONMENTS = ('Ollama Local', 'Ollama Remote', 'llama.cpp Local', 'Remote / Custom')
PROFILES = ('Auto', 'Gemma 4', 'Qwen 2.5 VL', 'Qwen 3.x Vision', 'Generic', 'Legacy', 'Custom', 'Disabled')
QUALITIES = ('Adaptive', 'Economy', 'Balanced', 'High')
TIERS = {
    'Gemma 4': (322560, 645120, 1290240),
    'Qwen 2.5 VL': (200704, 602112, 1003520),
    'Qwen 3.x Vision': (262144, 1048576, 2097152),
    'Generic': (250000, 1000000, 2000000),
}
ARCH = {
    'gemma4': 'Gemma 4', 'gemma4moe': 'Gemma 4',
    'qwen2vl': 'Qwen 2.5 VL', 'qwen2_5vl': 'Qwen 2.5 VL', 'qwen25vl': 'Qwen 2.5 VL',
    'qwen3vl': 'Qwen 3.x Vision', 'qwen3vlmoe': 'Qwen 3.x Vision',
    'qwen35': 'Qwen 3.x Vision', 'qwen35moe': 'Qwen 3.x Vision',
}
GIB = 1024**3


def name_profile(name):
    name = str(name).lower()
    if re.search(r'(?<![a-z0-9])gemma[-_ .]?4(?!\d)', name):
        return 'Gemma 4'
    if re.search(r'(?<![a-z0-9])qwen[-_ ]?2[._-]?5[-_ ]?vl', name):
        return 'Qwen 2.5 VL'
    if re.search(r'(?<![a-z0-9])qwen[-_ ]?3(?:[-_ ]?vl|[._-]?[568](?!\d))', name):
        return 'Qwen 3.x Vision'
    return 'Generic'


def metadata_profile(meta):
    if not isinstance(meta, dict):
        return None
    caps = meta.get('capabilities')
    if isinstance(caps, list) and 'vision' not in caps:
        return 'Generic'
    info = meta.get('model_info') or {}
    details = meta.get('details') or {}
    if not isinstance(info, dict) or not isinstance(details, dict):
        return None
    arch = info.get('general.architecture') or details.get('family')
    return ARCH.get(str(arch).lower(), 'Generic') if arch else None


def endpoint(url, route):
    p = urlsplit(str(url).strip())
    if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password or p.query or p.fragment:
        raise ValueError('unsupported Ollama metadata URL')
    return urlunsplit((p.scheme, p.netloc, p.path.rstrip('/') + route, '', ''))


def loopback(url):
    try:
        p = urlsplit(url)
        endpoint(url, '')
        return p.hostname == 'localhost' or ipaddress.ip_address(p.hostname).is_loopback
    except (ValueError, TypeError):
        return False


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def ollama_metadata(url, route, model=None):
    # Only the explicitly selected endpoint receives the model identifier.
    # No prompts, images, credentials, proxy redirects or model-load requests.
    try:
        body = None if model is None else json.dumps({'model': model, 'verbose': False}).encode()
        req = Request(endpoint(url, route), data=body, headers={'Content-Type': 'application/json'})
        opener = build_opener(ProxyHandler({}), _NoRedirect())
        with opener.open(req, timeout=2.5) as response:
            raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            return None
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def local_gpu_memory():
    """Single physical NVIDIA GPU only; no CUDA context initialization."""
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=memory.free,memory.total',
                            '--format=csv,noheader,nounits'], capture_output=True,
                           text=True, timeout=2, check=True)
        rows = [s for s in r.stdout.splitlines() if s.strip()]
        if len(rows) != 1:
            return None
        free, total = [int(x.strip()) * 1024**2 for x in rows[0].split(',')]
        if 0 <= free <= total and total > 0:
            # A loopback port may still be a remote tunnel. Require an actual
            # Ollama compute process on this sole visible physical GPU before
            # interpreting free memory as relevant to the selected backend.
            processes = subprocess.run(['nvidia-smi', '--query-compute-apps=process_name',
                                        '--format=csv,noheader'], capture_output=True,
                                       text=True, timeout=2, check=True)
            if any('ollama' in line.lower() for line in processes.stdout.splitlines()):
                return free, total
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def canonical_model(name):
    name = str(name).strip()
    return name if ':' in name.rsplit('/', 1)[-1] else name + ':latest'


def resident_match(data, model, num_ctx):
    if not isinstance(data, dict) or type(num_ctx) is not int or num_ctx <= 0:
        return False
    rows = data.get('models')
    if not isinstance(rows, list):
        return False
    # Do not assume partial CPU/GPU offload, a different context, or a cloud
    # alias is a confirmed local fully resident model.
    for r in rows:
        if not isinstance(r, dict):
            continue
        if canonical_model(r.get('model') or r.get('name') or '') != canonical_model(model):
            continue
        size, vram, context = r.get('size'), r.get('size_vram'), r.get('context_length')
        return (type(size) is int and type(vram) is int and size > 0 and vram >= size
                and type(context) is int and context == num_ctx and not r.get('remote_model'))
    return False


def select_adaptive(family, count, free, total):
    """Uncalibrated conservative tier thresholds; only used after residency check."""
    reserve = max(2 * GIB, total // 10)
    # Per-image extra headroom is a policy threshold, not measured allocation.
    if family != 'Generic' and free >= reserve + count * GIB:
        return 'High'
    if free >= reserve + count * GIB // 2:
        return 'Balanced'
    return 'Economy'


def resolve_profile(settings, count):
    profile = settings['model_profile']
    quality = settings['quality']
    env = settings['environment']
    model, url = settings['model'], settings['url']
    info = {'environment': env, 'image_count': count, 'requested_quality': quality}
    if profile in ('Legacy', 'Disabled', 'Custom'):
        if profile == 'Legacy': caps = (1000000, 250000)
        elif profile == 'Disabled': caps = (0, 0)
        else: caps = (settings['picture_max_pixels'], settings['boundary_max_pixels'])
        info.update(profile=profile, quality='Manual', reason='Explicit profile')
        return dict(zip(('picture_max_pixels','boundary_max_pixels'), caps)), info
    local = env == 'Ollama Local' and loopback(url)
    remote = env in ('Ollama Remote', 'Remote / Custom') or (env == 'Ollama Local' and bool(url) and not loopback(url))
    if profile == 'Auto' and remote:
        info.update(profile='Disabled', quality='Manual', reason='Remote backend: original image resolution')
        return {'picture_max_pixels':0, 'boundary_max_pixels':0}, info
    if profile == 'Auto':
        meta = ollama_metadata(url, '/api/show', model) if count and model and local else None
        detected = metadata_profile(meta)
        profile = detected or name_profile(model)
        info['detection'] = 'Ollama metadata' if detected else 'Model name / Generic fallback'
    else:
        info['detection'] = 'Manual family'
    reason = 'Explicit quality tier'
    if quality == 'Adaptive':
        quality = 'Economy'
        if not count:
            reason = 'No vision images'
        elif not local:
            reason = 'Local Ollama GPU not confirmed'
        elif not model:
            reason = 'Model not configured'
        else:
            memory = local_gpu_memory()
            if memory is None:
                reason = 'Single local NVIDIA GPU / Ollama compute process not confirmed'
            else:
                free, total = memory
                info.update(free_vram_mib=free//1024**2, total_vram_mib=total//1024**2)
                ps = ollama_metadata(url, '/api/ps')
                if resident_match(ps, model, settings['num_ctx']):
                    quality = select_adaptive(profile, count, free, total)
                    reason = 'Resident model and matching context; conservative headroom heuristic'
                else:
                    reason = 'Cold load, partial offload, or unknown/changed context; Economy fallback'
    info.update(profile=profile, quality=quality, reason=reason)
    cap = TIERS[profile][('Economy','Balanced','High').index(quality)]
    return {'picture_max_pixels':cap,'boundary_max_pixels':cap}, info
