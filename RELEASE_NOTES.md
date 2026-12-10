# OBVPM Director v0.7.0 — Context-Aware Directing

From prompt composition to context-aware scene direction: v0.7.0 brings reusable character references, centralized context management, native OBVPM bundles and more reliable nonlinear directing to MiniMax H3 in ComfyUI.

**[Watch the installation and feature walkthrough](https://youtu.be/lr9s8cKtACQ)** · [README](README.md) · [Changelog](CHANGELOG.md)

## Highlights

- **RefMods and Context Prepare:** multiple visual RefMods, editable character descriptions, regular Picture references, environment subjects, automatic mapping, visual previews, reference roles and retention controls.
- **Native OBVPM bundles:** direct integration with `h3_timeline_outputs`, `h3_ref_images` and `mods`, with separate manual and bundle workspaces.
- **Nonlinear directing:** distinguish narrative cut boundaries from technical pin frames for Extend, Prepend and Bridge. Respect temporal cast presence and current reference bindings, without changing native conditioning.
- **DIRECT and materialization:** two-pass orchestration, independent analysis/recipe reuse, optional Auto-Approve, and strict validation. FAIL blocks automatic approval.
- **Initial audio context support:** use timeline metadata and the user's intended audio role. No acoustic analysis, transcription, lyrics or beat detection.
- **H3 skill alignment and context optimization:** refined cinematography, performance, dialogue and continuity instructions; compact LLM-side context and 0.25 MP boundary frames keep the tested 8192-context profile practical. Native Picture analysis remains capped at 1 MP per image.
- **Consolidated package:** one installation, 17 registered node classes, a streamlined manual Vanilla Request Builder and retained legacy node IDs.

## Upgrade and workspaces

Stop ComfyUI and back up your workflows. Update the existing package, or install the release ZIP into `custom_nodes`. Do not load duplicate copies. Development users must move both `h3-prompt-composer` and `obvpm-director-refmod-dev` outside `custom_nodes` before installing the consolidated package. Restart ComfyUI and hard-refresh the browser. Refresh saved analyses with both gates open when appropriate.

- [Vanilla workspace](examples/H3-Director-Portable-Vanilla.json)
- [OBVPM workspace](examples/H3-Director-Portable-OBVPM.json)

Both include quick-start instructions, empty model paths, open materialization gates and Auto-Approve disabled. Configure your own external LLM backend and models.

## Compatibility and verification

The final runtime and prompt skills are identical to the locally accepted RC.1. The final package updates public version metadata, documentation and tutorial links. Internal skill provenance retains the verified dev15d policy identity. See [TEST_REPORT.md](TEST_REPORT.md) for automated checks and historical exclusions. Live acceptance of the consolidated RC.1 was reported successful by the maintainer; model-dependent generation quality remains outside the test guarantee.

OBVPM Timeline 0.6.0/0.6.1 may require the separate native Partial Execution correction. No upstream files are patched or distributed. Native RefMod audio weight zero is recommended. No third-party supporter workflows or model weights are included.
