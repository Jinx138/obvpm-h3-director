# H3 OBVPM Director v0.7.4 — Compatibility & Reliability

A maintenance release for the new OBVPM generation and ComfyUI frontend. Existing workflows and Director node interfaces are retained.

## Compatibility

- **OBVPM Timeline 0.7.0 / 0.7.1:** DIRECT's analysis/composition phase uses the Timeline's single-job raw transport where available. It retains the exact Shot Editor partial-execution target and duplicate/frozen submission guards. Native generation and Seed Hunt still follow the normal OBVPM queue path. Older installations without that transport retain the guarded legacy path; no new mandatory dependency is introduced.
- **ComfyUI 0.50.0:** DIRECT can recover missing frontend materialization from the successful job's correlated Analysis Snapshot and Shot State payloads, including nested execution IDs. Incomplete payloads or changed nodes/widgets are not accepted. The existing native callbacks remain supported.
- **Natural dialogue attribution:** recognize clear subject-led staging before a speaker marker, including references to the listener. Use the actual grounded speaker for stable S1/S2 mappings instead of the last mentioned Subject. Preserve exact dialogue wording, first-vocal-event numbering, ambiguity checks and the stricter rules for split quotations. No new Composer instructions or automatic rewriting of dialogue.
- **Native H3 Prompt integration:** OBVPM Core 0.3.1 / Timeline 0.7.1 (020) now support a connected Recipe Prompt with the native read-only viewer, subject/picture labels and the Recipe resolver. Thanks to Chanon for upstream integration. No separate Director prompt-editor patch is required with these versions. OBVPM Core 0.3.0 may still need the earlier upstream compatibility patch if using the new native H3 Prompt node; direct Recipe wiring remains an option.

## Updating

Stop ComfyUI, back up your workflows and update the existing Director installation (keep only one copy). Restart ComfyUI and hard-refresh your browser. The four portable examples retain their existing graph wiring; no 019/020 workflow migration is required. The Director no longer needs the separate local queue, materialization or speaker-attribution installers included in the development process. If you have local patched files in a Git checkout, preserve them outside the checkout before updating or use a clean release ZIP. Do not copy backup files into the new installation.

Native optional features such as Spark Attention have their own ComfyUI minimum versions. This release does not make Spark or ComfyUI 0.50.0 mandatory for the Director. Leave optional prompt-based Picture filtering off with DIRECT until its interaction with Recipe transformations and restore has been verified.

## Verification

The maintainer successfully exercised the three local hotfixes in real workflows: native prompt display and Recipe metadata, generation, clip restore, upscale under 020, DIRECT on ComfyUI 0.50.0, Extend and repeated speaker changes. The consolidated release adds a guarded legacy transport fallback and portable module lookup; these are covered by isolated tests, not certified on every browser/backend combination. See TEST_REPORT.md for automated results and remaining scope. No supporter-only OBVPM source files, private workflows, prompts or models are distributed.

Thanks to Chanon for OBVPM and to the community for testing.

---

# H3 OBVPM Director v0.7.3 — Timeline-Aware Director

This update is about directing nonlinearly: return to an earlier scene, switch tracks or projects, and continue working with the right shot context rather than the last edited shot. It also improves performance direction and dialogue validation without taking creative control away from the user.

## Timeline-aware directing

- **Shot-scoped analysis:** the Director Core now exposes its materialized Pass 1 snapshot and associated Director Context through native OBVPM Restore. Clip and project changes no longer need to carry over an unrelated raw analysis. Recompose reuses a matching snapshot; older clips without one can show their saved Composer-normalized analysis and require a fresh analysis to rebuild the raw snapshot.
- **Project-scoped Direction History:** Previous, Next, Save, Delete and explicit import/export remain available. With a native project open, the Bundle Request Builder stores its history in `.obvpm-director-history.json` in that project's output folder. Late execution results are attributed to the submitted project, and conflicting edits are guarded by revisions. Vanilla and project-less workflows retain workflow-local history.
- **Restore-safe navigation:** externally restored Directions become the current draft. Browsing history and returning to the draft no longer depend on a cursor left behind by a different clip.
- **Fresh reference maps:** when the upstream reference sources change, Context Prepare invalidates the previous execution payload. Stale thumbnails and editing controls no longer masquerade as the active cast; execute Prepare to refresh the current map. The Saved Shot Map remains historical. Clip selection does not automatically queue a new analysis.

## Performance and dialogue

- More actor-specific initiative, responses and timing in Pass 1; improved preservation of individual performances in Pass 2. General Flavour skills use more neutral pacing language, and supplied audio cues influence performance where motivated by the intended action. Deliberate musical timing and choreography remain available. Model preferences can still affect the generated prompt and video.
- Dialogue Authority recognizes supported staging prefixes and unambiguous short-name aliases for cast identities. A single authoritative quotation may be distributed across successive dialogue tags for the same speaker. Exact wording, repetitions, order, speaker attribution and valid H3 dialogue syntax remain protected. Separate user quotations are not silently merged.
- **MANUAL APPLIED:** a consciously applied, materialized shot can be distinguished from an unaccepted saved FAIL. The original validation report remains available. Manual approval is tied to the saved shot and prompt state; it is not inferred retroactively from older materialized shots. Auto-Approve still requires a fresh PASS or WARNING.

## Updating

Back up existing workflows and stop ComfyUI before replacing the Director. Keep only one installation. Restart and hard-refresh your browser. The four portable examples remain available (Vanilla, OBVPM llama.cpp, native Ollama and experimental OpenAI-compatible); their graph wiring and model defaults are unchanged.

For an existing OBVPM workflow, keep the outer **Director Core and Shot Editor** together in `Director Engine [restore]`, retain `Director Inputs [restore]`, and keep Recipe Prompt alone in `Director Prompt [restore]`. Enable native Sync Settings when restoring clips. No `[restore]` group inside the Core is needed. The supplied OBVPM workspaces already use this layout. No changes to native OBVPM source files are required by the Director update.

Legacy workflow-local histories are not automatically assigned to a project. Back up the old workflow JSON; use Import History to deliberately import a history export or saved workflow into the desired project, bearing in mind that old histories may mix several projects. New project histories are stored alongside the native project metadata; include the hidden history file in project backups.

## Verification

The maintainer has accepted dev13 after extended local use, including a deliberate wrong-speaker test that correctly failed validation. The consolidated package retains the exact accepted runtime and skill files, with updated public workspace metadata and documentation. The full automated run passed 364 of 365 Python tests (one historical skip), 14 current frontend suites, nine JS syntax checks and the Chromium layout regression. See `TEST_REPORT.md` for scope and limitations. Fresh import and inference on every backend have not been independently certified; official OpenAI API inference remains untested.

## License and credits

GPL-3.0-only, with the original MIT notice retained in `LICENSES/MIT.txt`. Thank you to Chanon for OBVPM, and to lludlow for the OpenAI-compatible contribution. See `NOTICE.md`.

---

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
