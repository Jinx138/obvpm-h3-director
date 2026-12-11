# OBVPM Director

**Direct the scene. Keep control of the prompt.**

OBVPM Director is a local, two-pass directing layer for **MiniMax H3 Ref2VA in ComfyUI**, with optional native OBVPM timeline integration. Describe what should happen in natural language, provide your visual references, and turn that direction into a structured H3 prompt. The Director helps plan character identity, blocking, performance, camera movement, atmosphere, dialogue and continuity while leaving the final prompt under your control.

[Latest release](https://github.com/Jinx138/obvpm-h3-director/releases/latest) · [v0.7.0 video tutorial](https://youtu.be/lr9s8cKtACQ) · [Quick start](#quick-start) · [Release notes](RELEASE_NOTES.md)

## v0.7.0 — Context-Aware Directing

![OBVPM Director v0.7.0: Context Prepare, Bundle Request Builder, Director Core and Shot Editor](docs/images/obvpm-director-v0.7.0-workspace.webp)

*The Director integrated into an OBVPM workflow, with two visual RefMods, a scenery reference and a materialized shot. The portable example includes only the Director workspace.*

[**Watch the v0.7.0 installation and feature walkthrough on YouTube.**](https://youtu.be/lr9s8cKtACQ)

## What you can do

- **Reusable character identities:** use multiple H3 RefMods alongside regular image references. Edit character descriptions and keep identity separate from wardrobe, action and performance.
- **Unified Context Prepare:** manage visual references in one place, inspect previews, assign reference roles and retention, and review automatic Picture and Subject mapping. Environment references can be treated as subjects in their own right.
- **Native OBVPM bundles:** connect to existing timeline, reference-image and RefMod bundles instead of recreating the generation workflow inside the Director.
- **Nonlinear directing:** Extend, Prepend and Bridge use neighbouring clip context. Narrative cut boundaries guide the action, while technical pin frames inform physical continuity. Current reference bindings take precedence over historical identities.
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

Run that command from `ComfyUI/custom_nodes`. Alternatively, download the release ZIP and extract its single `h3-prompt-composer` folder there. Use only one Director installation. Restart ComfyUI and hard-refresh your browser (Ctrl+Shift+R).

### Upgrade from v0.6.x or development builds

Back up your workflows and stop ComfyUI. For a normal Git or Manager installation, update the existing package rather than installing a second copy. If you have the local development setup, move **both** `h3-prompt-composer` and `obvpm-director-refmod-dev` outside `custom_nodes`, then install the consolidated package. Do not leave renamed backups inside `custom_nodes`.

Existing node identifiers and legacy request-builder interfaces are retained. The new compact Vanilla Request Builder uses a separate internal node ID to avoid shifting sockets in saved workflows. After updating, open both materialization gates and use DIRECT when you want to refresh saved analysis with the current context. Back up before replacing or migrating existing workflows.

### LLM backend and dependencies

The Director uses external LLM nodes for its two inference passes. The llama.cpp workspaces use [ComfyUI-llama-multimodal](https://github.com/craftingmod/ComfyUI-llama-multimodal) and its supported llama.cpp runtime. Follow that project's installation instructions in your ComfyUI Python environment. Supply your own compatible GGUF models and matching vision projector (`mmproj`) for the Analyst. The Composer can use a text-only model. Model weights are not included.

The OBVPM workspace also requires the relevant [OBVPM](https://github.com/chanon/comfyui-obvpm), [OBVPM Timeline](https://github.com/chanon/comfyui-obvpm-timeline) and [KJNodes](https://github.com/kijai/ComfyUI-KJNodes) integrations. The Vanilla workspace does not require the Get/Set nodes or the full OBVPM timeline workflow.

#### OpenAI-compatible servers

To keep the LLM out of ComfyUI's process (no load/unload between passes), open **[`examples/H3-Director-Portable-OBVPM-OpenAI.json`](examples/H3-Director-Portable-OBVPM-OpenAI.json)** instead. Both passes use **H3 Director OpenAI-Compatible Generate (obvpm)**, which calls `POST <base_url>/chat/completions` on any compatible server: LM Studio, llama.cpp `llama-server`, vLLM, Ollama, oMLX, OpenRouter or OpenAI. No extra node pack or Python dependency is needed.

- **base_url:** include `/v1`, e.g. `http://<host>:1234/v1` (LM Studio; enable *Serve on Local Network* for a different machine), `http://<host>:11434/v1` (Ollama), `https://openrouter.ai/api/v1`.
- **model:** the exact id from `GET <base_url>/models`. Pass #1 needs a vision-capable model; reference pictures are sent as base64 JPEG `image_url` parts in prepared reference order.
- **api_key_env:** the *name* of an environment variable that holds the key (e.g. `OPENROUTER_API_KEY`), set before ComfyUI starts. Leave empty for local servers. The key is never written into the workflow or image metadata.
- **extra_body:** JSON merged into the request for server-specific options (`top_p`, `{"reasoning": {"enabled": false}}` on OpenRouter, `{"chat_template_kwargs": {"enable_thinking": false}}` on vLLM / llama-server). Reasoning returned as `reasoning_content`, `reasoning` or `<think>` tags goes to the `thinking` output, not the response.
- **VRAM Handoff** is disabled in this example; enable it only when the LLM server shares a GPU with ComfyUI. Context length is configured on the server.

## Portable workspaces

| Workspace | Use it for |
| --- | --- |
| [Vanilla H3](examples/H3-Director-Portable-Vanilla.json) | Manual pictures, optional direct visual RefMods, manual duration and compact Request Builder. |
| [OBVPM](examples/H3-Director-Portable-OBVPM.json) | Native timeline, reference image and RefMod bundles, with automatic timeline duration. |
| [OBVPM with OpenAI-compatible inference](examples/H3-Director-Portable-OBVPM-OpenAI.json) | The same OBVPM bundles, with both Director passes running on a configured server. |

Download the corresponding JSON and open or copy it into your ComfyUI workflow. The workspaces ship with empty model paths, open materialization gates and Auto-Approve off. The included Quick Start notes explain how to connect the nodes. In the OBVPM workflow, keep the Recipe Prompt alone in its own `[restore]` group and retain the other intended restore group names.

## Quick start

1. **Prepare references.** Branch the same images and visual RefMods used by native H3 into Context Prepare. For OBVPM, connect `h3_ref_images`, `h3_timeline_outputs` and optionally `mods` using the supplied Get/Set templates. Reuse an existing `Set_mods` instead of creating duplicates.
2. **Inspect your context.** Execute Context Prepare, use Edit Pictures / Edit RefMods to define roles, purpose, retention and character descriptions, then execute Prepare again to refresh the previews and Reference Map. In Vanilla, connect manual pictures and set the duration in the compact Request Builder.
3. **Direct the scene.** Describe the action and intention in natural language. Quote exact dialogue. Choose a Director Flavour if desired.
4. **Press DIRECT.** The Analyst develops the scene, the Composer creates the H3 prompt, and the Validator checks the result.
5. **Review and generate.** With Auto-Approve off, inspect the result and apply the approved prompt to Recipe. Connect Recipe Prompt to native H3 and use the generation controls. Enable Auto-Approve only after the native generation path is correctly connected.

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

With Shot Editor materialized, edit Recipe Prompt directly and run native generation without repeating the two LLM passes. Open both gates when references, audio context or the intended scene change and a new analysis is needed. A saved status is not necessarily a freshly validated result. Additional debug or preview output nodes connected to LLM branches can cause unexpected inference; disconnect them when testing materialization.

### Recommended starting profiles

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

## Compatibility and limitations

- The v0.7.0 development and local acceptance work used OBVPM Timeline 0.6.1 (workflow 017). Other versions and LLM backends may require different setup. Native OBVPM Timeline 0.6.0/0.6.1 can incorrectly route selected-node execution through the timeline queue; use an upstream version with the correction or a separately verified upstream-compatible fix. The Director does not patch OBVPM files.
- Visual RefMods are the recommended starting point. Set native RefMod `audio_weight` to **0** unless deliberately testing audio conditioning. Higher weights caused speaker swaps, unintended speech and distorted audio in local experiments; the Director does not change native weights.
- Audio context is metadata-based, not acoustic analysis, transcription, lyrics recognition or beat detection. Direct audio/video inputs are reserved for future work.
- Generated performance, identity fidelity, dialogue timing and sound are model-dependent. The Validator checks prompt contracts; it is not a guarantee of generated video quality.
- If a snapshot fails to parse, the Director does not materialize invalid analysis. Review the report and refresh context when needed. After frontend updates, restart and hard-refresh the browser.

See [release notes](RELEASE_NOTES.md), [changelog](CHANGELOG.md), [test report](TEST_REPORT.md) and [roadmap](ROADMAP.md).

## Tutorials

- [v0.7.0 — Installation, RefMods and Context-Aware Directing](https://youtu.be/lr9s8cKtACQ)
- [v0.6.5 tutorial](https://youtu.be/GEOEDY68o9Q) (previous version)
- [v0.6.0 tutorial](https://youtu.be/jMFrAsUYXUQ) (previous version)

## Credits

Special thanks to [chanon](https://github.com/chanon) for OBVPM and its timeline, generation and editing capabilities. OBVPM Director is an independent companion project. It does not redistribute OBVPM's implementation, supporter-only workflows, proprietary model weights or other exclusive assets.

Licensed under [MIT](LICENSE).
