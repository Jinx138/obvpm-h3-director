"""Client-side IMAGE sizing, independent of any model's vision tokenizer.

A zero cap means preserve source resolution. This deliberately does not send
unverified runtime parameters to an LLM server or promise a token count.
"""
import math
from .vision_profiles import ENVIRONMENTS, PROFILES, QUALITIES, resolve_profile

TYPE = 'H3_DIRECTOR_VISION_BUDGET'
PICTURE_MAX_PIXELS = 1_000_000
BOUNDARY_MAX_PIXELS = 250_000
MAX_PIXELS = 16_000_000


def normalize_vision_budget(value=None):
    if value is None:
        return {'picture_max_pixels': PICTURE_MAX_PIXELS,
                'boundary_max_pixels': BOUNDARY_MAX_PIXELS}
    if not isinstance(value, dict):
        raise ValueError('Connect a valid H3 Director Vision Budget.')
    expected = {'picture_max_pixels', 'boundary_max_pixels'}
    if set(value) != expected:
        raise ValueError('Vision Budget must specify Picture and Boundary pixel caps.')
    result = {}
    for key in ('picture_max_pixels', 'boundary_max_pixels'):
        cap = value[key]
        if type(cap) is not int or not 0 <= cap <= MAX_PIXELS:
            raise ValueError(f'{key} must be an integer from 0 to {MAX_PIXELS}.')
        result[key] = cap
    return result



def normalize_vision_settings(value=None):
    if isinstance(value, dict) and value.get('schema') == 'vision_profile_v1':
        fields = {'schema','picture_max_pixels','boundary_max_pixels','environment','model_profile','quality','model','url','num_ctx'}
        if set(value) != fields:
            raise ValueError('Invalid Vision Budget profile settings.')
        normalize_vision_budget({k: value[k] for k in ('picture_max_pixels','boundary_max_pixels')})
        if value['environment'] not in ENVIRONMENTS or value['model_profile'] not in PROFILES or value['quality'] not in QUALITIES:
            raise ValueError('Invalid Vision Budget environment, family or quality.')
        if not isinstance(value['model'], str) or not isinstance(value['url'], str) or type(value['num_ctx']) is not int or value['num_ctx'] < 0:
            raise ValueError('Invalid Vision Budget model or context settings.')
        return dict(value)
    return normalize_vision_budget(value)


def deferred_vision_budget(settings):
    return settings.get('schema') == 'vision_profile_v1'


def limit_vision_image(image, max_pixels=PICTURE_MAX_PIXELS):
    """Aspect-preserving, downscale-only sizing of a valid ComfyUI IMAGE."""
    if not hasattr(image, 'shape') or len(image.shape) != 4:
        return image, None
    batch, height, width, channels = map(int, image.shape)
    if min(batch, height, width) <= 0 or channels not in (1, 3, 4):
        return image, None
    if max_pixels == 0 or height * width <= max_pixels:
        return image, {'from': [width, height], 'to': [width, height], 'scaled': False}
    scale = math.sqrt(max_pixels / (height * width))
    w = max(1, int(width * scale))
    h = max(1, int(height * scale))
    # Extremely thin images can exceed the cap after clamping an axis to one.
    if w * h > max_pixels:
        if w >= h:
            w = max(1, max_pixels // h)
        else:
            h = max(1, max_pixels // w)
    import torch.nn.functional as F
    resized = F.interpolate(image.permute(0, 3, 1, 2).contiguous(),
                            size=(h, w), mode='area').permute(0, 2, 3, 1).contiguous()
    return resized, {'from': [width, height], 'to': [w, h], 'scaled': True}


class H3DirectorVisionBudget:
    CATEGORY = 'obvpm/director'
    FUNCTION = 'build'
    RETURN_TYPES = (TYPE,)
    RETURN_NAMES = ('vision_budget',)
    DESCRIPTION = ('Optional Director-only image pixel limits. Connect to Context Prepare. '
                   'Zero preserves original resolution. These are not model vision-token limits. '
                   'Auto detects the Analyst model family; Adaptive uses conservative local Ollama memory checks. '
                   'The model runtime can independently resize images. Native H3 inputs are unaffected.')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {
            'picture_max_pixels': ('INT', {'default': PICTURE_MAX_PIXELS, 'min': 0, 'max': MAX_PIXELS,
                'step': 1000, 'tooltip': 'Per native Picture pixel cap for Analyst only. 0 = preserve resolution. Not a vision-token count.'}),
            'boundary_max_pixels': ('INT', {'default': BOUNDARY_MAX_PIXELS, 'min': 0, 'max': MAX_PIXELS,
                'step': 1000, 'tooltip': 'Per technical/narrative boundary image pixel cap for Analyst only. 0 = preserve resolution. Not a vision-token count.'}),
            'environment': (list(ENVIRONMENTS), {'default':'Ollama Local','tooltip':'Select the actual Analyst execution environment. Local Ollama memory checks require a loopback URL and a single NVIDIA GPU.'}),
            'model_profile': (list(PROFILES), {'default':'Custom','tooltip':'Auto uses local Ollama metadata or model name; remote Auto preserves source resolution. Generic is conservative. Custom preserves existing pixel settings. Disabled preserves original resolution.'}),
            'quality': (list(QUALITIES), {'default':'Balanced','tooltip':'Adaptive uses conservative local Ollama VRAM thresholds; cold or unverified allocations fall back to Economy. No OOM guarantee. Manual tiers are backend independent.'}),
        }, 'optional': {
            'model': ('STRING', {'forceInput':True,'tooltip':'Analyst model name, ideally from the same connectivity node as Gen #1.'}),
            'url': ('STRING', {'forceInput':True,'tooltip':'Ollama Analyst URL, used only for model metadata and running-model status.'}),
            'options': ('DICT', {'tooltip':'Connect Gen #1 Ollama Options. Adaptive checks that the resident context equals the requested num_ctx.'}),
        }}

    @classmethod
    def IS_CHANGED(cls, model_profile='Custom', quality='Balanced', **kwargs):
        # Metadata and global memory are external state. Reevaluate only when
        # the analysis branch executes; materialized gates remain authoritative.
        if model_profile == 'Auto' or (model_profile not in ('Custom','Legacy','Disabled') and quality == 'Adaptive'):
            return float('nan')
        return False

    def build(self, picture_max_pixels=PICTURE_MAX_PIXELS, boundary_max_pixels=BOUNDARY_MAX_PIXELS,
              environment='Ollama Local', model_profile='Custom', quality='Balanced', model='', url='', options=None):
        caps = normalize_vision_budget({'picture_max_pixels': picture_max_pixels,
                                        'boundary_max_pixels': boundary_max_pixels})
        # Keep the original payload and positional widget contract for dev3.
        if model_profile == 'Custom' and environment == 'Ollama Local':
            return (caps,)
        context = options.get('num_ctx', 0) if isinstance(options, dict) else 0
        context = context if type(context) is int and context > 0 else 0
        settings = {'schema':'vision_profile_v1', **caps, 'environment':environment,
                    'model_profile':model_profile,'quality':quality,'model':str(model or ''),
                    'url':str(url or ''),'num_ctx':context}
        return (normalize_vision_settings(settings),)
