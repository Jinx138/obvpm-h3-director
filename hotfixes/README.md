# Temporary OBVPM Timeline partial-execution hotfix

> **v0.7.4 and newer:** The Director now isolates Phase A via the native raw transport where available (verified with Timeline 0.7.0/0.7.1). Do not apply this historical patch to those releases. It remains relevant only to affected older Timeline builds without the native route.

This is an optional compatibility workaround for OBVPM Timeline's queue handling when using the Director's DIRECT button or native single-node execution. Chanon has approved the fix, but it has not yet been integrated into the official OBVPM release (as of December 12, 2026).

## Symptoms

```text
Prompt execution failed
Error: Director phase refused a non-targeted, duplicate or frozen submission
```

This error can have other causes. In affected OBVPM Timeline versions, the queue wrapper may interfere with ComfyUI's partial-execution targets. The Director's safety guard then refuses the submission rather than risking unintended full-workflow execution.

## Installation

The patch was originally developed for OBVPM Timeline 0.6.0. Use it only on an affected installation that does not already contain the upstream fix. It is not a replacement for OBVPM and contains no upstream source files.

1. Stop ComfyUI.
2. Download [obvpm_partial_execution_hotfix.py](obvpm_partial_execution_hotfix.py) (use GitHub's Raw download) into your ComfyUI application directory (the directory containing `main.py` and `custom_nodes`).
3. From that directory, check the patch anchors, then apply the patch only if preflight succeeds.

```sh
python obvpm_partial_execution_hotfix.py --check
python obvpm_partial_execution_hotfix.py
```

For Windows portable ComfyUI, from the ComfyUI application directory, the bundled Python can usually be invoked as:

```powershell
..\python_embeded\python.exe obvpm_partial_execution_hotfix.py --check
..\python_embeded\python.exe obvpm_partial_execution_hotfix.py
```

4. Restart ComfyUI and hard-refresh your browser (Ctrl+Shift+R). Try DIRECT with an empty queue.

The script changes only `custom_nodes/comfyui-obvpm-timeline/web/h3_tl_queue.js`, creates a backup, and refuses to patch if the expected wrappers are missing or ambiguous. For nonstandard installations use `--file` to specify the actual JavaScript file. A successful preflight confirms matching anchors, not universal compatibility.

## Rollback

Stop ComfyUI and run:

```sh
python obvpm_partial_execution_hotfix.py --rollback
```

Use the same Python executable and working directory as for installation. The script refuses rollback if the current file differs from the expected patched backup, so it will not silently overwrite later updates. Restart ComfyUI and refresh the browser.

Do not reapply this workaround once OBVPM includes the upstream fix. No changes to the Director's execution guard are needed.

If the problem persists, report your Director, OBVPM Timeline, ComfyUI and frontend versions, and whether you use the Vanilla or OBVPM workflow.
