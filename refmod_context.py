"""Standalone prototype: read-only semantic adapter for H3_REF_MODS."""
import base64
import hashlib
import io
import json
import math
import re
from collections import OrderedDict
from pathlib import Path

NODE_ID = 'H3DirectorRefModContext'
ROLES = ('character', 'voice', 'environment', 'object', 'motion', 'style', 'generic')
AUDIO_WARNING = ('Audio RefMods may cause distorted speech, unintended dialogue and unreliable voice assignment in MiniMax H3. ' 
                 'Setting audio weights to 0 is recommended until a reliable workaround is available. ' 
                 'The RefMod stack is unchanged.')
_DIRECTOR_SUFFIX = re.compile(r'[_-]refmod$', re.I)
_SUFFIX = re.compile(r'[_-](?:visual|video|audio)$', re.I)


def _get(obj, name, default=None):
    return getattr(obj, name, default)


def _hash(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()[:20]


def _base(s):
    return _SUFFIX.sub('', str(s).strip()) or 'unnamed'


def _fingerprint(mod):
    # Sample only a few latent elements; never transfer the full latent to CPU.
    latent = _get(mod, 'latent')
    fields = [str(_get(mod, k, '')) for k in ('name', 'kind', 'description', 'concept_type', 'latent_h', 'latent_w', 'latent_t', 'bundle_index')]
    try:
        shape = tuple(latent.shape)
        fields.append(str(shape))
        if all(shape):
            import torch
            # Index in N dimensions rather than flattening potentially non-contiguous tensors.
            samples = []
            for i in range(17):
                coord = tuple(((i * (j + 3) * 7919) % d) for j, d in enumerate(shape))
                samples.append(latent[coord])
            values = torch.stack(samples).detach().float().cpu().tolist()
            fields.append(repr(values))
    except Exception:
        pass
    return _hash('\x1f'.join(fields))


def _group_key(mod):
    path = str(_get(mod, 'path', '') or '')
    name = str(_get(mod, 'name', '') or 'unnamed')
    if path:
        p = Path(path)
        if p.suffix.lower() == '.safetensors':
            p = p.with_suffix('')
        # Do not strip the suffix of arbitrary bundle file names.
        stem = p.name if int(_get(mod, 'bundle_index', -1)) >= 0 else _base(p.name)
        return 'path:' + str(p.parent / stem), _base(name), 'path'
    return 'name:' + _base(name).casefold(), _base(name), 'name'


def _role(concepts, visual):
    if 'identity' in concepts or 'character' in concepts:
        return 'character'
    if not visual and 'voice' in concepts:
        return 'voice'
    for role, labels in [('environment', {'environment','location','scene','background'}), ('object', {'object','prop','clothing'}), ('motion', {'motion','action','pose_motion'}), ('style', {'style','lighting','color','colour'})]:
        if labels.intersection(concepts):
            return role
    return 'generic'


def _preview(data):
    from PIL import Image, ImageOps
    if not isinstance(data, (bytes, bytearray)):
        data = data.detach().cpu().contiguous().numpy().tobytes()
    if len(data) > 32 * 1024 * 1024:
        raise ValueError('Embedded picture exceeds preview size limit')
    with Image.open(io.BytesIO(data)) as im:
        if im.width * im.height > 64_000_000:
            raise ValueError('Embedded picture exceeds preview pixel limit')
        im = ImageOps.exif_transpose(im).convert('RGB')
        im.thumbnail((448, 448), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        im.save(buffer, 'JPEG', quality=78)
    return 'data:image/jpeg;base64,' + base64.b64encode(buffer.getvalue()).decode('ascii')


def _allowed_file(path):
    # Only use backend-provided paths inside registered model roots, never paths from the UI.
    import folder_paths
    roots = [Path(folder_paths.models_dir) / 'refmods']
    try:
        roots.extend(Path(p) for p in folder_paths.get_folder_paths('refmods'))
    except (KeyError, AttributeError):
        pass
    p = Path(path)
    if p.suffix.lower() != '.safetensors':
        p = Path(str(p) + '.safetensors')
    p = p.resolve()
    return p if any(p.is_relative_to(r.resolve()) for r in roots) and p.is_file() else None


def _indices(n, cap=8):
    return list(range(n)) if n <= cap else [round(i * (n - 1) / (cap - 1)) for i in range(cap)]


def _previews(mod):
    frames = _get(mod, 'enc_frames') or {}
    if isinstance(frames, dict) and frames:
        keys = sorted((k for k in frames if re.fullmatch(r'enc_\d+', k)), key=lambda k: int(k[4:]))
        return len(keys), [{'index': int(keys[i][4:]), 'src': _preview(frames[keys[i]])} for i in _indices(len(keys))]
    path = _get(mod, 'path', '')
    if not path:
        return 0, []
    p = _allowed_file(path)
    if p is None:
        return 0, []
    from safetensors import safe_open
    with safe_open(str(p), framework='pt', device='cpu') as f:
        # Only read encoder images explicitly associated with this bundle member.
        meta = f.metadata() or {}
        records = []
        for value in meta.values():
            try:
                doc = json.loads(value)
                if isinstance(doc, dict) and ('kind' in doc or 'encoder_images' in doc):
                    records.append(doc)
            except (TypeError, ValueError):
                continue
        if len(records) != 1:
            return 0, []
        record = records[0]
        if record.get('kind') == 'bundle':
            members = record.get('members') or record.get('refs') or []
            idx = _get(mod, 'bundle_index', -1)
            if not isinstance(idx, int) or not 0 <= idx < len(members):
                return 0, []
            record = members[idx]
        enc = record.get('encoder_images') or {}
        n = len(enc.get('times') or record.get('enc_times') or [])
        prefix = enc.get('prefix', 'enc_')
        keys = set(f.keys())
        if not n or not all(f'{prefix}{i}' in keys for i in range(n)):
            return 0, []
        return n, [{'index': i, 'src': _preview(f.get_tensor(f'{prefix}{i}'))} for i in _indices(n)]


def _parse_state(value, warnings):
    try:
        state = json.loads(value or '{}')
        if not isinstance(state, dict):
            raise ValueError('expected JSON object')
        return state
    except (TypeError, ValueError) as e:
        warnings.append(f'Invalid editor state: {e}. Original descriptions used.')
        return {}


def inspect_stack(mods, prompt_hint='', editor_state='{}', enabled=True, with_previews=True):
    warnings, errors, infos = [], [], []
    state = _parse_state(editor_state, warnings)
    groups = OrderedDict()
    if not isinstance(mods, (list, tuple)):
        errors.append('Unsupported H3_REF_MODS container; expected list of (mod, strength).')
        mods = []
    # Group exact repeated objects, then pair only unambiguous logical names/paths.
    seen = {}
    for i, row in enumerate(mods):
        try:
            mod, strength = row
            strength = float(strength)
            kind = str(_get(mod, 'kind', ''))
            if not math.isfinite(strength) or kind not in ('image', 'video', 'audio'):
                raise ValueError('invalid strength or kind')
            if strength <= 0:
                continue
            key, name, origin = _group_key(mod)
            if id(mod) not in seen:
                fp = _fingerprint(mod)
                seen[id(mod)] = fp
            else:
                fp = seen[id(mod)]
            g = groups.setdefault(key, {'name': name, 'origin': origin, 'members': OrderedDict()})
            m = g['members'].setdefault((kind, fp), {'mod': mod, 'kind': kind, 'fingerprint': fp, 'strengths': []})
            m['strengths'].append(strength)
        except Exception as e:
            errors.append(f'Stack row {i+1}: {e}')
    # A name collision is not a license to invent a voice/character association.
    expanded = []
    for key, g in groups.items():
        members = list(g['members'].values())
        vis = [m for m in members if m['kind'] != 'audio']
        aud = [m for m in members if m['kind'] == 'audio']
        if len(vis) > 1 or len(aud) > 1:
            warnings.append(f"{g['name']}: multiple distinct members share a name/path; kept separate. Set distinct names and roles in the editor.")
            expanded.extend((key + ':' + m['fingerprint'], g, [m]) for m in members)
        else:
            expanded.append((key, g, members))
            if vis and aud and g['origin'] == 'name':
                infos.append(f"{g['name']}: visual/audio pairing inferred from member names (Picker does not expose a source path).")
    refs, ui_refs = [], []
    for key, g, members in expanded:
        rid = 'rm_' + _hash(key)
        name = g['name']
        concepts, descriptions, member_data = [], [], []
        fingerprints = {}
        visual = audio = voice = False
        preview_count, previews = 0, []
        tokens = 0
        for m in members:
            mod, kind = m['mod'], m['kind']
            modality = 'audio' if kind == 'audio' else 'visual'
            concept = str(_get(mod, 'concept_type', 'generic') or 'generic').strip().lower()
            desc = str(_get(mod, 'description', '') or '').strip()
            if concept not in concepts:
                concepts.append(concept)
            if desc and desc not in descriptions:
                descriptions.append(desc)
            fingerprints[modality] = m['fingerprint']
            visual |= modality == 'visual'
            audio |= modality == 'audio'
            voice |= modality == 'audio' and concept == 'voice'
            combined = modality == 'visual' and _get(mod, 'audio_latent') is not None and int(_get(mod, 'ref_audio_t', 0) or 0) > 0
            if combined:
                audio = True
                voice |= str(_get(mod, 'audio_concept_type', '')).lower() == 'voice'
            try:
                nt = int(_get(mod, 'token_count', 0))
            except Exception:
                nt = 0
            tokens += max(0, nt) * len(m['strengths'])
            member_data.append({'name': str(_get(mod, 'name', '')), 'kind': kind, 'concept_type': concept, 'description': desc, 'strengths': m['strengths'], 'copies': len(m['strengths']), 'tokens_per_copy': nt})
            if with_previews and modality == 'visual':
                try:
                    preview_count, previews = _previews(mod)
                except Exception as e:
                    warnings.append(f'{name}: embedded preview unavailable ({e}).')
        original = '\n'.join(descriptions)
        if not original and len(expanded) == 1 and str(prompt_hint or '').strip():
            original = str(prompt_hint).strip()
            warnings.append(f'{name}: using optional prompt_hint fallback.')
        elif not original and str(prompt_hint or '').strip():
            warnings.append(f'{name}: aggregate prompt_hint not assigned to a specific member.')
        saved = state.get(rid, {})
        if not isinstance(saved, dict):
            saved = {}
        old_fps = saved.get('fingerprints', {})
        if not isinstance(old_fps, dict):
            old_fps = {}
        common = set(old_fps).intersection(fingerprints)
        if saved and any(old_fps[k] != fingerprints[k] for k in common):
            warnings.append(f'{name}: stored override belongs to changed reference data; original used until re-edited.')
            saved = {}
        elif saved and not common:
            warnings.append(f'{name}: override matched by reference key only; verify after modality change.')
        role = saved.get('role', _role(set(concepts), visual))
        if role not in ROLES:
            role = _role(set(concepts), visual)
        description = str(saved.get('description', original))
        default_name = _DIRECTOR_SUFFIX.sub('', name) or name
        display_name = str(saved.get('name', default_name)).strip() or default_name
        if not description.strip():
            warnings.append(f'{display_name}: no Director description.')
        if with_previews and visual and not previews:
            warnings.append(f'{display_name}: no embedded JPEG preview; semantic context remains usable.')
        ref = {'reference_id': rid, 'name': display_name, 'role': role,
               'director_description': description, 'visual_active': visual, 'audio_active': audio,
               'voice_reference': voice, 'concept_types': concepts}
        refs.append(ref)
        ui_refs.append({**ref, 'original_name': default_name, 'original_description': original,
                        'default_role': _role(set(concepts), visual), 'members': member_data,
                        'fingerprints': fingerprints, 'override_applied': bool(saved),
                        'preview_count': preview_count, 'previews': previews, 'stack_tokens': tokens})
    active_audio = [r['name'] for r in refs if r['audio_active']]
    audio_warning = ('Audio RefMods active (' + ', '.join(active_audio) + '). ' + AUDIO_WARNING) if active_audio else ''
    if audio_warning:
        warnings.append(audio_warning)
    names = [r['name'].casefold() for r in refs]
    if len(names) != len(set(names)):
        warnings.append('Duplicate reference names; assign distinct Director names.')
    if not refs:
        warnings.append('No active RefMods in the input stack.')
    status = '\n'.join([f"{'DISABLED' if not enabled else 'ERROR' if errors else 'READY WITH WARNINGS' if warnings else 'READY'} | {len(refs)} active logical references" + (' | AUDIO REFMODS ACTIVE' if audio_warning else ''), f"{sum(r['stack_tokens'] for r in ui_refs)} reported stack tokens (before Apply)"] + [f"{r['name']} | {r['role']} | visual={r['visual_active']} audio={r['audio_active']}" for r in refs] + ['ERROR: '+x for x in errors] + ['WARNING: '+x for x in warnings] + ['INFO: '+x for x in infos])
    context = {'schema_version': 1, 'enabled': bool(enabled), 'ready': not errors, 'references': refs if enabled else [], 'warnings': warnings, 'errors': errors, 'info': infos}
    ui = {'references': ui_refs, 'status': status, 'enabled': bool(enabled), 'audio_warning': audio_warning}
    return context, status, ui


class H3DirectorRefModContext:
    CATEGORY = 'obvpm/director'
    FUNCTION = 'build'
    OUTPUT_NODE = True
    RETURN_TYPES = ('H3_REF_MODS', 'H3_DIRECTOR_REFMOD_CONTEXT', 'STRING')
    RETURN_NAMES = ('mods', 'refmod_context', 'status')
    DESCRIPTION = 'RefMod stack inspector and Director description editor. Optional stable visual-first ordering; weights and latent objects are unchanged. Pictures are UI previews only.'

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {
            'use_refmods': ('BOOLEAN', {'default': True, 'tooltip': 'Enable semantic Director context. Does not disable the RefMods in the generation path.'}),
            'editor_state': ('STRING', {'default': '{}', 'multiline': False, 'tooltip': 'Serialized per-reference description overrides. Managed by the editor.'}),
            'stack_order': (['original', 'visual_first'], {'default': 'original', 'tooltip': 'Experimental: original preserves the upstream stack; visual_first moves standalone audio rows after visual rows, preserving order within each modality. Does not split combined AV members or change weights.'}),
        }, 'optional': {
            'mods': ('H3_REF_MODS', {'tooltip': 'Connect the final RefMod Picker or Load H3 RefMods stack.'}),
            'prompt_hint': ('STRING', {'forceInput': True, 'tooltip': 'Optional fallback for one logical reference with no member description.'}),
        }}

    def build(self, use_refmods=True, editor_state='{}', mods=None, prompt_hint='', stack_order='original'):
        stack = [] if mods is None else mods
        context, status, ui = inspect_stack(stack, prompt_hint, editor_state, use_refmods)
        # Inspect upstream order so the editor and stable reference IDs do not
        # change when the experimental generation order is toggled.
        actual = 'original'
        notes = []
        if stack_order == 'visual_first' and not context['errors']:
            if all(isinstance(row, (tuple, list)) and len(row) == 2 and _get(row[0], 'kind') in ('image', 'video', 'audio') for row in stack):
                stack = sorted(stack, key=lambda row: _get(row[0], 'kind') == 'audio')
                actual = 'visual_first'
                if any(_get(row[0], 'kind') != 'audio' and _get(row[0], 'audio_latent') is not None and _get(row[0], 'ref_audio_t', 0) for row in stack):
                    notes.append('Combined AV members are not split; their audio remains attached.')
            else:
                notes.append('Unsupported rows; original stack preserved.')
        elif stack_order != 'original':
            notes.append('Unsupported stack or order; original stack preserved.')
        order_rows = []
        if isinstance(stack, (list, tuple)):
            for i, row in enumerate(stack):
                try:
                    mod, weight = row
                    order_rows.append(f"{i+1:02d} | {_get(mod, 'name', '?')} | {_get(mod, 'kind', '?')} | weight={weight}")
                except Exception:
                    order_rows.append(f'{i+1:02d} | invalid row')
        status += '\nStack order: ' + actual + (' (requested: ' + str(stack_order) + ')' if actual != stack_order else '')
        if order_rows:
            status += '\n' + '\n'.join(order_rows)
        for note in notes:
            status += '\nINFO: ' + note
        context['stack_order'] = actual
        ui['status'] = status
        return {'ui': {'refmod_context_ui': [json.dumps(ui, ensure_ascii=False)]}, 'result': (stack, context, status)}


NODE_CLASS_MAPPINGS = {NODE_ID: H3DirectorRefModContext}
NODE_DISPLAY_NAME_MAPPINGS = {NODE_ID: 'H3 Director RefMod Context (obvpm)'}
