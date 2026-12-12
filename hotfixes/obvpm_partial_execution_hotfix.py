#!/usr/bin/env python3
"""Local OBVPM Timeline 0.6.0 partial-execution compatibility test.
Run from the ComfyUI application directory. No upstream files are bundled.
"""
import argparse
from pathlib import Path
import shutil

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--check', action='store_true', help='Check anchors without writing')
p.add_argument('--rollback', action='store_true', help='Restore original backup')
p.add_argument('--file', type=Path, default=Path('custom_nodes/comfyui-obvpm-timeline/web/h3_tl_queue.js'))
a = p.parse_args()
if a.check and a.rollback:
    p.error('--check and --rollback are mutually exclusive')
path = a.file
backup = path.with_name(path.name + '.pre-partial-execution.bak')
changes = [
    ('app.queuePrompt = async function (number, batchCount, ...rest) {',
     '\n    // Local hotfix: explicit node execution is not a timeline Run.\n    if (Array.isArray(rest[0]?.queueNodeIds) && rest[0].queueNodeIds.length > 0) {\n        return tlAppQueuePrompt(number, batchCount, ...rest);\n    }'),
    ('api.queuePrompt = async function (number, data, ...rest) {',
     '\n    // Local hotfix: preserve partial-execution targets and bypass timeline job preparation.\n    if (Array.isArray(rest[0]?.partialExecutionTargets) && rest[0].partialExecutionTargets.length > 0) {\n        return tlQueuePromptBelow(number, data, ...rest);\n    }'),
]

def patched(s):
    for anchor, addition in changes:
        if s.count(anchor) != 1:
            raise SystemExit('Refused: expected exactly one matching wrapper: ' + anchor)
        if anchor + addition not in s:
            s = s.replace(anchor, anchor + addition, 1)
    return s

if not path.is_file():
    raise SystemExit('File not found: ' + str(path))
raw = path.read_bytes()
source = raw.decode('utf-8')
if a.rollback:
    if not backup.is_file():
        raise SystemExit('No backup found: ' + str(backup))
    old = backup.read_bytes()
    if patched(old.decode('utf-8')).encode('utf-8') != raw:
        raise SystemExit('Refused: current file differs from the expected patched backup.')
    shutil.copy2(backup, path)
    print('Restored:', path)
else:
    new = patched(source).encode('utf-8')
    if new == raw:
        print('Already patched:', path)
    elif backup.exists() and backup.read_bytes() != raw:
        raise SystemExit('Refused: existing backup differs from current source.')
    elif a.check:
        print('Preflight OK; both wrapper anchors found. No changes written.')
    else:
        if not backup.exists():
            shutil.copy2(path, backup)
        tmp = path.with_name(path.name + '.partial-execution.tmp')
        tmp.write_bytes(new)
        shutil.copymode(path, tmp)
        tmp.replace(path)
        print('Patched:', path)
        print('Backup:', backup)
