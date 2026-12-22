"""Director-owned project history; no changes to native OBVPM files.

A verified project.json pointer authorizes exactly one small adjacent history
file. Native project ID and folder must both agree. All writes are atomic;
manual edits use compare-and-swap revisions and execution appends merge under
one process lock. Never infer a queued project's identity from the live UI.
"""
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import threading

SCHEMA = 'obvpm-director-project-history-v1'
FILE = '.obvpm-director-history.json'
LIMIT = 100
MAX_TEXT = 65536
MAX_FILE = 32 * 1024 * 1024
LOCK = threading.RLock()
LOG = logging.getLogger('obvpm.director.history')


class RevisionConflict(ValueError):
    pass


def project_pointer(value):
    if not isinstance(value, dict):
        raise ValueError('Missing project pointer')
    project_id, folder = value.get('id'), value.get('folder')
    if not isinstance(project_id, str) or not re.fullmatch(r'[0-9a-f]{32}', project_id):
        raise ValueError('Invalid native project ID')
    if not isinstance(folder, str) or not folder.strip() or len(folder) > 1024:
        raise ValueError('Invalid native project folder')
    folder = folder.replace('\\', '/')
    if folder.startswith('/') or ':' in folder or any(p in ('', '.', '..') for p in folder.split('/')):
        raise ValueError('Project folder must be relative to ComfyUI output')
    return {'id': project_id, 'folder': folder}


def history_path(root, pointer):
    pointer = project_pointer(pointer)
    root = Path(root).resolve(strict=True)
    folder = (root / pointer['folder']).resolve(strict=True)
    if folder == root or not folder.is_relative_to(root) or not folder.is_dir():
        raise ValueError('Project folder outside ComfyUI output')
    project_file = folder / 'project.json'
    if project_file.is_symlink() or not project_file.is_file() or project_file.stat().st_size > 1024 * 1024:
        raise ValueError('Missing or invalid native project metadata')
    project = json.loads(project_file.read_text(encoding='utf-8'))
    if not isinstance(project, dict) or project.get('obvpm_project') != 1 or project.get('id') != pointer['id']:
        raise ValueError('Project ID does not match project.json')
    path = folder / FILE
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError('Invalid Director history file')
    return path


def clean_pair(item):
    if not isinstance(item, dict) or any(not isinstance(item.get(k), str) or len(item[k]) > MAX_TEXT for k in ('direction', 'reference_roles')):
        raise ValueError('Invalid or oversized history entry')
    return {k: item[k] for k in ('direction', 'reference_roles')}


def clean_entries(entries):
    if not isinstance(entries, list) or len(entries) > LIMIT:
        raise ValueError('Invalid history entry count')
    return [clean_pair(item) for item in entries]


def load(path, project_id):
    if not path.exists():
        return {'schema': SCHEMA, 'project_id': project_id, 'revision': 0, 'entries': []}
    if path.stat().st_size > MAX_FILE:
        raise ValueError('Director history file too large')
    data = json.loads(path.read_text(encoding='utf-8'))
    if (not isinstance(data, dict) or data.get('schema') != SCHEMA or data.get('project_id') != project_id
            or type(data.get('revision')) is not int or data['revision'] < 0):
        raise ValueError('Invalid history schema or project ID; file left unchanged')
    return {'schema': SCHEMA, 'project_id': project_id, 'revision': data['revision'], 'entries': clean_entries(data.get('entries'))}


def atomic_write(path, data):
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')
    if len(payload) > MAX_FILE:
        raise ValueError('Director history file too large')
    fd, temp = tempfile.mkstemp(prefix='.director-history-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def operate(root, pointer, operation='read', entries=None, revision=None):
    pointer = project_pointer(pointer)
    with LOCK:
        path = history_path(root, pointer)
        data = load(path, pointer['id'])
        if operation == 'read':
            return data
        if operation == 'append':
            pair = clean_pair(entries)
            if not any(v.strip() for v in pair.values()):
                return data
            updated = [p for p in data['entries'] if p != pair] + [pair]
            updated = updated[-LIMIT:]
        elif operation == 'replace':
            if type(revision) is not int or revision != data['revision']:
                raise RevisionConflict('History changed; reload before editing')
            updated = clean_entries(entries)
        else:
            raise ValueError('Unknown history operation')
        if updated != data['entries']:
            data = {**data, 'revision': data['revision'] + 1, 'entries': updated}
            atomic_write(path, data)
        return data


def project_from_prompt(prompt):
    """Use actual submitted graph, not current timeline or latest browser state."""
    if not isinstance(prompt, dict):
        return None
    timelines = [n for n in prompt.values() if isinstance(n, dict)
                 and n.get('class_type') in ('H3Timeline', 'H3Timeline (obvpm)')]
    if len(timelines) != 1:
        return None
    try:
        raw = timelines[0]['inputs']['sequence']
        if not isinstance(raw, str):
            return None
        doc = json.loads(raw)
        return project_pointer(doc.get('project'))
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def output_root():
    import folder_paths
    return folder_paths.get_output_directory()


def record_execution(prompt, pair):
    pointer = project_from_prompt(prompt)
    if pointer is None:
        return {'project_id': None, 'stored': False}
    try:
        data = operate(output_root(), pointer, 'append', pair)
        return {'project_id': pointer['id'], 'stored': True, 'revision': data['revision']}
    except (ValueError, OSError, ImportError) as exc:
        LOG.warning('Project history not recorded: %s', exc)
        return {'project_id': pointer['id'], 'stored': False}


def register_routes():
    # ComfyUI has a PromptServer instance before loading custom nodes. Tests and
    # standalone imports need no HTTP server and must not register duplicates.
    import sys
    server = sys.modules.get('server')
    instance = getattr(getattr(server, 'PromptServer', None), 'instance', None)
    if instance is None or getattr(instance, '_obvpm_director_history_route', False):
        return
    from aiohttp import web
    import asyncio

    @instance.routes.post('/obvpm/director/project_history')
    async def project_history_route(request):
        try:
            if request.content_length is not None and request.content_length > MAX_FILE:
                raise ValueError('History request too large')
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError('Invalid history request')
            operation = body.get('operation', 'read')
            if operation not in ('read', 'replace'):
                raise ValueError('Invalid history operation')
            data = await asyncio.to_thread(operate, output_root(), body.get('project'),
                                           operation, body.get('entries'), body.get('revision'))
            return web.json_response(data)
        except RevisionConflict as exc:
            return web.json_response({'error': str(exc)}, status=409)
        except (ValueError, OSError, TypeError) as exc:
            return web.json_response({'error': str(exc)}, status=400)

    instance._obvpm_director_history_route = True
