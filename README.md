# OBVPM Director

**Direct the scene. Keep control of the prompt.**

OBVPM Director is a local, two-pass directing layer for **MiniMax H3 Ref2VA in ComfyUI**, with optional native OBVPM timeline integration. Describe what should happen in natural language, provide your visual references, and turn that direction into a structured H3 prompt. The Director helps plan character identity, blocking, performance, camera movement, atmosphere, dialogue and continuity while leaving the final prompt under your control.

[Latest release](https://github.com/Jinx138/obvpm-h3-director/releases/latest) · [v0.7.0 video tutorial](https://youtu.be/lr9s8cKtACQ) · [Quick start](#quick-start) · [Release notes](RELEASE_NOTES.md)

> **v0.7.3 — Timeline-Aware Director.** Shot-scoped analysis restore, project-scoped Direction History, restore-safe reference maps, more natural performance direction and refined dialogue validation. Manual Apply is distinguished from the Validator verdict. See the [release notes](RELEASE_NOTES.md) and [verification status](TEST_REPORT.md).

## v0.7.0 — Context-Aware Directing

![OBVPM Director v0.7.0: Context Prepare, Bundle Request Builder, Director Core and Shot Editor](docs/images/obvpm-director-v0.7.0-workspace.webp)

*The Director integrated into an OBVPM workflow, with two visual RefMods, a scenery reference and a materialized shot. The portable example includes only the Director workspace.*

[**Watch the v0.7.0 installation and feature walkthrough on YouTube.**](https://youtu.be/lr9s8cKtACQ)

## What you can do

- **Reusable character identities:** use multiple H3 RefMods alongside regular image references. Edit character descriptions and keep identity separate from wardrobe, action and performance.
- **Unified Context Prepare:** manage visual references in one place, inspect previews, assign reference roles and retention, and review automatic Picture and Subject mapping. Environment references can be treated as subjects in their own right.
- **Native OBVPM bundles:** connect to existing timeline, reference-image and RefMod bundles instead of recreating the generation workflow inside the Director.
- **Nonlinear directing:** Extend, Prepend and Bridge use neighbouring clip context. Narrative cut boundaries guide the action, while technical pin frames inform physical continuity. Current reference bindings take precedence over historical identities.
- **Timeline-aware state:** native restore reloads the matching Core snapshot and Shot Editor; the Bundle Direction History follows the active OBVPM project. A stale reference map is invalidated until Context Prepare runs again.
- **DIRECT and materialization:** run the Analyst and Composer together, freeze the analysis to iterate on composition, or freeze the approved prompt for seed hunting and manual editing. Optional Auto-Approve passes a fresh PASS or WARNING; FAIL stops automatic approval.
- **Initial audio context:** use available OBVPM timeline audio metadata and user direction to distinguish relevant audio, export audio and cinematic music roles. The Director does not listen to audio or transcribe it.
- **Expressive H3 prompting:** selected Flavour skills support creative staging, cinematography, lighting, micro-motion, performance and dialogue. Exact user-supplied dialogue remains authoritative.

The Director handles scene semantics and prompt composition. **OBVPM remains responsible for timeline editing, conditioning, rendering, takes, Recipes and native Seed Hunt.** H3 determines the realized video and audio quality.

## Installation and updates

### Install

Install `h3-obvpm-director` through ComfyUI Manager/Registry where available, or clone this repository into `ComfyUI/custom_nodes`:

```bash
git clone https://github.com/Jinx138/obvpm-h3-director.git
```

Run that command from `ComfyUI/custom_nodes`. Alternatively, download the release ZIP and extract its single `h3-obvpm-director` folder there. Use only one Director installation. Restart ComfyUI and hard-refresh your browser (Ctrl+Shift+R).

### Upgrade from earlier releases or development builds

Back up your workflows and stop ComfyUI. For a normal Git or Manager installation, update the existing package rather than installing a second copy. For a ZIP upgrade, move your existing Director folder outside `custom_nodes` before extracting the new one. If you have the old local development setup, move both `h3-prompt-composer` and `obvpm-director-refmod-dev` outside `custom_nodes`. Do not leave renamed backups inside `custom_nodes`.

Existing node identifiers and legacy request-builder interfaces are retained. The new compact Vanilla Request Builder uses a separate internal node ID to avoid shifting sockets in saved workflows. After updating, open both materialization gates and use DIRECT when you want to refresh saved analysis with the current context. Back up before replacing or migrating existing workflows.

### LLM backend and dependencies

The Director supports interchangeable LLM backends for its two inference passes. The llama.cpp and native Ollama workspaces use [ComfyUI-llama-multimodal](https://github.com/craftingmod/ComfyUI-llama-multimodal) with the appropriate backend. Follow that project's installation instructions in your ComfyUI Python environment. For llama.cpp supply your own GGUF models and matching vision projector (`mmproj`) for the Analyst. The Composer can use a text-only model. For native Ollama, install the ImageList nodes and ensure the dependency frontend is built. The API workspace uses the Director's own experimental OpenAI-compatible node. Model weights are not included.

The OBVPM workspace also requires the relevant [OBVPM](https://github.com/chanon/comfyui-obvpm), [OBVPM Timeline](https://github.com/chanon/comfyui-obvpm-timeline) and [KJNodes](https://github.com/kijai/ComfyUI-KJNodes) integrations. The Vanilla workspace does not require the Get/Set nodes or the full OBVPM timeline workflow.

## Portable workspaces

| Workspace | Use it for |
| --- | --- |
| [Vanilla H3](examples/H3-Director-Portable-Vanilla.json) | Manual pictures, optional direct visual RefMods, manual duration and compact Request Builder. |
| [OBVPM · llama.cpp](examples/H3-Director-Portable-OBVPM-LlamaCpp.json) | Native timeline, reference image and RefMod bundles, with automatic timeline duration. |
| [OBVPM · native Ollama (experimental)](examples/H3-Director-Portable-OBVPM-Ollama.json) | Shared local/remote Ollama connection inside Core, independent options, optional internal VRAM Handoff and model-default sampling. |
| [OBVPM · OpenAI-compatible (experimental)](examples/H3-Director-Portable-OBVPM-OpenAI.json) | Same OBVPM bundle architecture, with both inference passes sent to an OpenAI-compatible endpoint. See [API setup and testing status](DEV_OPENAI.md). |

Download the corresponding JSON and open or copy it into your ComfyUI workflow. The llama.cpp workspaces ship with empty model paths; the Ollama and API workspaces ship without a selected model. Once the required Core connections are in place, their status displays `Model not configured` until the required model IDs are supplied. All ship with open materialization gates and Auto-Approve off. The included Quick Start notes explain how to connect the nodes. In the OBVPM workflow, keep Recipe Prompt alone in `Director Prompt [restore]`, keep the outer Core and Shot Editor in `Director Engine [restore]`, and retain `Director Inputs [restore]`. Enable native Sync Settings for clip restore. Existing workflows can use the same group names without rebuilding the Core.

## Quick start

1. **Prepare references.** Branch the same images and visual RefMods used by native H3 into Context Prepare. For OBVPM, connect `h3_ref_images`, `h3_timeline_outputs` and optionally `mods` using the supplied Get/Set templates. Reuse an existing `Set_mods` instead of creating duplicates.
2. **Inspect your context.** Execute Context Prepare, click an entity card to edit the associated Pictures or RefMods, roles, purpose, retention and character descriptions. Execute Prepare again to refresh the previews and **reference map**; **saved shot map** displays the captured shot independently. In legacy frontends without DOM widgets, use Edit Pictures / Edit RefMods. In Vanilla, connect manual pictures and set the duration in the compact Request Builder.
3. **Direct the scene.** Describe the action and intention in natural language. Quote exact dialogue. Choose a Director Flavour if desired.
4. **Press DIRECT.** The Analyst develops the scene, the Composer creates the H3 prompt, and the Validator checks the result.
5. **Review and generate.** With Auto-Approve off, inspect the result and use **APPLY** in Shot Editor to copy the approved prompt to Recipe. Connect Recipe Prompt to native H3 and use the generation controls. Enable Auto-Approve only after the native generation path is correctly connected.

```text
Pictures / RefMods → Context Prepare ─┐
Flavour + Direction + Timeline/Duration ─→ Request Builder
                         ↓
              Analyst → Analysis Snapshot
                         ↓
              Composer → Validator
                         ↓
              Shot Editor → Recipe Prompt → H3
```

### Materialization and iteration

| Core | Shot Editor | DIRECT behaviour |
| --- | --- | --- |
| OFF | OFF | Analyze and compose. |
| ON | OFF | Recompose from the saved analysis. |
| Either | ON | Reuse the approved Recipe with Auto-Approve on; otherwise DIRECT does not execute. |

With Shot Editor materialized, edit Recipe Prompt directly and run native generation without repeating the two LLM passes. Open both gates when references, audio context or the intended scene change and a new analysis is needed. Switching Core materialized from ON to OFF also opens its connected Shot Editor gate; turning Core ON does not freeze Shot Editor. A saved status is not necessarily a freshly validated result. Additional debug or preview output nodes connected to LLM branches can cause unexpected inference; disconnect them when testing materialization.

### Project History and saved shots

In the Bundle Request Builder, Previous / Next, Save, Delete and Import / Export History remain available. With a valid active native project, history belongs to that project (up to 100 entries) and is saved as `.obvpm-director-history.json` next to `project.json`. Include this file in project backups. Switching clips or tracks retains the project history; switching projects loads that project's archive. Vanilla and project-less workflows use the existing workflow-local history. Legacy entries are preserved in saved workflow JSON; use Import History to explicitly merge an export or workflow into the current project. Old archives may contain multiple projects, so review them before importing.

The Core restores the raw Pass 1 analysis together with its matching Director Context. Older clips without a proven raw snapshot can show the saved Composer-normalized analysis instead; use fresh DIRECT with open gates if you need to recompose from a new analysis. A changed reference source invalidates the current Prepare map until Execute Node refreshes it. The saved shot map remains historical. Merely selecting a clip does not queue analysis.

The Validator permits consecutive segments of a single user quotation with the same speaker and unchanged wording/order, while still rejecting incorrect dialogue and speaker bindings. Applying a materialized shot manually records `MANUAL APPLIED` for the matching saved state. View Status retains the original validation verdict, and Auto-Approve still requires a fresh PASS or WARNING.

### llama.cpp — recommended starting profiles

| Setting | Analyst | Composer |
| --- | --- | --- |
| Model profile example | Gemma 4 Vision | Gemma 4 |
| Temperature | 0.45 | 0.50 |
| `n_ctx` | 8192 | 8192 |
| `max_tokens` | 4096 | 2048 |
| `n_batch` | 1024 | 1024 |
| `n_ubatch` | 0 | 0 |
| Thinking | Off | Off |
| Session unload | On | On |

These are tested starting points, not minimum hardware requirements or universal settings. Adjust the GPU layers, KV cache, context and quantization for your hardware and model. Native reference pictures sent to the Analyst are capped at 1 MP each; technical and narrative boundary frames are capped at 0.25 MP each. Original native H3 reference tensors are not resized by this LLM-only context preparation. Pixel area is not an exact vision-token count.

### Native Ollama setup

Open Core and select a vision-capable model in the shared Connectivity node. Both passes use it. Default server: `http://127.0.0.1:11434`. Independent Options nodes include only `num_ctx=49152` and `seed=42`; adjust context to your GPU and model. All other sampling and output options are Ignore (use model/server defaults). Thinking is off, JSON format is blank, and timeout is 240 seconds per pass. Optionally enable `format_json=json` for the Analyst or include `num_predict` if an explicit output cap is needed. Keep seed included for the Core seed controls.

VRAM Handoff is enabled inside Core for shared local GPUs; disable it for remote servers or separate GPUs. The Analyst keeps the model resident for 5 minutes, the Composer requests unload after response. Disable Composer unload if you prefer residency on a dedicated server. See the Quick setup note inside Core.

### OpenAI-compatible setup (experimental)

The API generator is adapted from [lludlow's PR #3](https://github.com/Jinx138/obvpm-h3-director/pull/3). The default endpoint is an unauthenticated local server, not the official OpenAI service. Enter the exact model IDs in both Generate nodes; the Analyst requires image support. The maintainer has not tested the official OpenAI API because they do not have API access. Community testing and feedback are welcome. See [API setup](DEV_OPENAI.md) for a proposed OpenAI configuration, environment-variable credentials, privacy and limitations. Mock HTTP transport tests do not establish live service compatibility.

### Choosing an LLM — local test observations

The Director benefits from models that can follow complex instructions, distinguish reference roles, reason about spatial continuity and produce reliable structured output. A vision-capable Analyst is particularly important; raw inference speed alone is not a good measure of directing quality.

Our initial local tests on an RTX 5090 (32 GB VRAM) primarily used relatively large, quantized models through Ollama. These are informal observations, not a standardized benchmark or a compatibility certification.

| Tested model | Local observations |
| --- | --- |
| Gemma 4 31B Dense (Q5_K_S) | Our current quality reference. Particularly convincing reference-role separation, spatial staging and structured directing. About 55 s for both passes in one short-scene test. |
| Gemma 4 26B-A4B MoE (Q6_K) | Very promising speed; about 22 s for both passes in a separate Extend test. Reference-role interpretation was less consistent than the dense model in another test. |
| Qwen3.6 35B-A3B variants (Tinyrick / Hauhau) | Fast and capable, around 22–25 s in short-scene tests. Some runs showed reference-binding or dialogue-format issues. |
| Qwen3.6 27B Dense (Fable, Q6_K) | Around 55 s in a short-scene test; promising restrained direction and continuity handling in other tests. |

Times cover both Director passes, not H3 video generation. Different scenes, context lengths, quantizations, model builds and runtime settings make these observations unsuitable for a definitive speed or quality ranking. Local model aliases and community variants may differ from their upstream checkpoints.

**Smaller models and quantization:** Smaller models may work well, but we have not systematically tested them yet. Aggressive low-bit quantization can reduce instruction-following precision, visual understanding and structured-output reliability. If a model repeatedly misinterprets reference roles or fails validation, consider a less aggressively quantized variant or a more capable model before assuming a Director bug. Q4–Q6 were common in our tests, not minimum requirements; leave enough memory for the vision encoder, KV cache and context. A successful Validator result is not proof of semantic or visual fidelity.

**Sampling and instruction-following precision:** Temperature changes how strongly the sampler favors likely tokens; `top_p` (nucleus sampling) and `top_k` restrict the set of candidate tokens. More permissive settings can encourage variety but may also increase inconsistent reference assignments, missed constraints or malformed structured output. Moderately lower temperature or a more selective sampling distribution can improve consistency for some models, especially in the Analyst and Composer's contract-sensitive tasks. Excessively restrictive settings can suppress useful alternatives, creative direction or lead to repetitive output; they do not guarantee factual accuracy or correct instruction following. The effect is model- and backend-dependent, and the settings interact. Start with the model author's recommended settings (or inspect the model/server defaults), change one parameter at a time, and compare the same neutral scene, references and seed. Judge both semantic fidelity and validation results, not just PASS. No systematic sampling sweep has been performed in our tests.

For native Ollama, start with the model's own sampling defaults and adjust only what your model and hardware require. The portable workflow deliberately leaves most sampling overrides disabled. Community feedback, especially from users of smaller models and GPUs with less VRAM, is welcome.

### Vision sizing

The existing Director-side 1 MP Picture and 0.25 MP boundary limits remain the default across the workspaces. No new adaptive profile, GPU probe or additional cleanup node is enabled in the portable examples. Experimental dev3/dev4 Vision Budget and Cleanup nodes remain registered for existing development graphs, but integration is deferred. See the [archived development notes](DEV_OLLAMA_VISION.md) for prototype details.

## Compatibility and limitations

- The v0.7.0 development and local acceptance work used OBVPM Timeline 0.6.1 (workflow 017). Other versions and LLM backends may require different setup. Native OBVPM Timeline 0.6.0/0.6.1 can incorrectly route selected-node execution through the timeline queue; use an upstream version with the correction or the [separate Partial Execution Hotfix](https://github.com/Jinx138/obvpm-h3-director/tree/main/hotfixes) (approved by Chanon according to the maintainer; not yet integrated as of December 12, 2026). The Director does not patch OBVPM files.
- `use_refmods` controls Director semantics only. OFF hides RefMods from the current Director reference view and excludes them from its cast while retaining saved assignments and native-stack warnings. Native H3 weights and links remain unchanged. The saved shot map is historical.
- Visual RefMods are the recommended starting point. Set native RefMod `audio_weight` to **0** unless deliberately testing audio conditioning. Higher weights caused speaker swaps, unintended speech and distorted audio in local experiments; the Director does not change native weights.
- Audio context is metadata-based, not acoustic analysis, transcription, lyrics recognition or beat detection. Direct audio/video inputs are reserved for future work.
- Generated performance, identity fidelity, dialogue timing and sound are model-dependent. The Validator checks prompt contracts; it is not a guarantee of generated video quality.
- DIRECT tracks its own jobs through execution events and Queue/History reconciliation. If a click reports a busy transaction, inspect the native Queue and wait for tracked work to finish or be cancelled; a subsequent deliberate DIRECT can run after recovery. No additional polling occurs while idle.
- If a snapshot fails to parse, the Director does not materialize invalid analysis. Review the report and refresh context when needed. After frontend updates, restart and hard-refresh the browser.

See [release notes](RELEASE_NOTES.md), [changelog](CHANGELOG.md), [test report](TEST_REPORT.md) and [roadmap](ROADMAP.md).

## Tutorials

- [v0.7.0 — Installation, RefMods and Context-Aware Directing](https://youtu.be/lr9s8cKtACQ)
- [v0.6.5 tutorial](https://youtu.be/GEOEDY68o9Q) (previous version)
- [v0.6.0 tutorial](https://youtu.be/jMFrAsUYXUQ) (previous version)

## Credits

Special thanks to [chanon](https://github.com/chanon) for OBVPM and its timeline, generation and editing capabilities. OBVPM Director is an independent companion project. It does not redistribute OBVPM's implementation, supporter-only workflows, proprietary model weights or other exclusive assets.

Starting with v0.7.2, licensed under [GNU GPL v3](LICENSE). Earlier MIT-licensed code retains its original [copyright and license notice](LICENSES/MIT.txt). UI design references and contribution credits: [NOTICE.md](NOTICE.md).
