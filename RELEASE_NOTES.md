# H3 OBVPM Director v0.7.2 — UI & Reliability Update

This update brings the Director closer to the native OBVPM visual language and improves reliability during longer editing sessions, especially when working with references, repeated DIRECT runs and native Seed Hunts.

## A cleaner Director interface

- Compact, theme-aware buttons and toolbars, clearer status messages, and improved use of space in Nodes 2.0.
- Entity-based reference cards combine Picture and RefMod previews. Click a card to edit its individual reference sources, roles, descriptions and retention settings.
- Separate **reference map** and **saved shot map** views distinguish the last prepared context from a previously captured shot.
- Persistent Picture assignments follow image identity, including references temporarily removed from the workflow.
- Turning Core materialized OFF also opens the connected Shot Editor gate, making deliberate re-analysis easier.

## Reliability fixes

- DIRECT recovers from interrupted hunts, deleted pending jobs and missing terminal events instead of becoming unresponsive until a browser refresh.
- Queue and History reconciliation is active only while Director-owned jobs are tracked. Duplicate-submission guards, exact partial-execution targets and validation requirements remain in place.
- RefMods disabled in Context Prepare no longer appear in the effective Director reference cards or copied reference map. Native H3 weights, warnings, Picture references and saved assignments are preserved.
- Fixed unwanted vertical expansion of toolbar and status rows, leaving flexible space to the prompt editor.

## Compatibility and update

The four portable workspaces remain available: Vanilla, OBVPM llama.cpp, native Ollama and experimental OpenAI-compatible. Node IDs, existing socket contracts, prompt skills, Validator rules and backend defaults are unchanged. Existing workflows do not need to be rebuilt.

Update the existing Director installation (keep only one copy), restart ComfyUI and hard-refresh your browser. The separate OBVPM partial-execution hotfix may still be required on affected Timeline versions. The Director does not install or modify the native Timeline sound engine.

## Verification

The consolidated source passes 354 Python tests (353 passed, one historical fixture skipped), twelve current JavaScript test scripts including fourteen queue-lifecycle cases, nine JavaScript syntax checks, and a Chromium layout regression. The earlier queue hotfix was confirmed in the maintainer's live editing workflow. The new RefMods-OFF correction and the complete packaged upgrade still require local ComfyUI acceptance. The official OpenAI API remains untested. See `TEST_REPORT.md` for scope and historical frontend fixture limitations.

## License

From v0.7.2 the Director is distributed under GNU GPL version 3 (GPL-3.0-only). The original MIT copyright and license notice is preserved in `LICENSES/MIT.txt`; previously granted rights remain unaffected. Thanks to Chanon for OBVPM and its UI design inspiration, and to lludlow for the OpenAI-compatible generator contribution. See `NOTICE.md`.

---

# OBVPM Director v0.7.1 — Multi-Backend Director

v0.7.1 adds native Ollama and an experimental OpenAI-compatible backend to the existing llama.cpp workspaces.

- Four portable examples with a common layout, updated Quick Start and backend setup notes, and no saved private prompts or credentials.
- Native Ollama uses the same model for both passes, internal shared Connectivity, separate Options, optional internal VRAM Handoff and Composer unload. Model/server sampling defaults are used except for context and seed; both timeouts are 240 seconds.
- OpenAI-compatible Core, adapted from [lludlow's PR #3](https://github.com/Jinx138/obvpm-h3-director/pull/3), remains experimental. The official OpenAI API has not been tested by the maintainer, who does not have API access. See [API setup and testing status](DEV_OPENAI.md).
- Missing model IDs and endpoints now receive separate setup diagnostics. Participating RefMod-only cast members retain a Subject when the existing performance contract identifies them, even without a native Picture.
- Adaptive Vision Budget integration is deferred. The portable examples use the original Director-side picture and boundary caps and no additional Vision Budget/Cleanup nodes. Prototype node IDs remain registered for existing dev3/dev4 workflows.
- Existing prompt skills, validator rules and targeted execution guard are unchanged from dev4. For affected OBVPM versions, see the [separate Partial Execution Hotfix](https://github.com/Jinx138/obvpm-h3-director/tree/main/hotfixes).

See [README](README.md) for all four workflows and [TEST_REPORT](TEST_REPORT.md) for the automated verification and remaining local acceptance steps. The final clean-install acceptance test is pending at packaging time; the official OpenAI API remains untested.

---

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
- [OBVPM workspace](examples/H3-Director-Portable-OBVPM-LlamaCpp.json)

Both include quick-start instructions, empty model paths, open materialization gates and Auto-Approve disabled. Configure your own external LLM backend and models.

## Compatibility and verification

The final runtime and prompt skills are identical to the locally accepted RC.1. The final package updates public version metadata, documentation and tutorial links. Internal skill provenance retains the verified dev15d policy identity. See [TEST_REPORT.md](TEST_REPORT.md) for automated checks and historical exclusions. Live acceptance of the consolidated RC.1 was reported successful by the maintainer; model-dependent generation quality remains outside the test guarantee.

OBVPM Timeline 0.6.0/0.6.1 may require the separate native Partial Execution correction. No upstream files are patched or distributed. Native RefMod audio weight zero is recommended. No third-party supporter workflows or model weights are included.
