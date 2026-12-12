# Archived dev4 Vision Budget prototype

> **Historical development notes, not the dev5 setup instructions.** In dev5 the Vision Budget and external VRAM Cleanup integration is deferred. The portable workspaces instead use the original image sizing and internal VRAM Handoff for local backends. Prototype nodes remain registered for compatibility with development graphs. For the current setup, see [README](README.md).

Based on dev3. Includes the existing native Ollama and participating-cast hotfixes. No GitHub or Registry write. Prompt skills, validator rules and native H3 conditioning are unchanged.

## Vision Budget

Connect `vision_budget` to Context Prepare or Context Prepare · Bundle. It sets **client-side pixels per image**, not the backend's actual vision-token count. Without a connection, original 1,000,000 Picture / 250,000 boundary pixel caps remain. Existing dev3 Custom settings retain their manual caps. `Legacy` restores the old caps; `Disabled` preserves the source dimensions. No image is upscaled or cropped by the Director.

The `environment`, `model_profile` and `quality` settings are independent. In Auto, local Ollama uses `/api/show` metadata and falls back to model-name detection or Generic. Both Pictures and technical/narrative boundary frames count towards the effective budget. Explicit Remote / Custom and Ollama Remote with Auto preserve source resolution, as does a non-loopback Ollama URL with Auto. Explicit manual profiles can still be selected if a remote server needs smaller uploads.

| Family | Economy (pixels) | Balanced (pixels) | High (pixels) |
|---|---:|---:|---:|
| Gemma 4 | 322560 | 645120 | 1290240 |
| Qwen 2.5 VL | 200704 | 602112 | 1003520 |
| Qwen 3.x Vision | 262144 | 1048576 | 2097152 |
| Generic | 250000 | 1000000 | 2000000 |

These are conservative initial client-side limits, not empirically calibrated model optima. The backend may resize images independently. `Adaptive` is experimental: it uses local NVIDIA memory statistics only when a loopback Ollama endpoint, one physical GPU, an Ollama GPU compute process, full reported model residency and an identical requested context size are all confirmed. This is a conservative heuristic, not proof that a loopback endpoint cannot be a remote tunnel. Select Remote explicitly for tunneled servers. An unloaded model, partial offload, missing metadata, unsupported GPU configuration, or ambiguous memory state falls back to Economy. The thresholds reserve at least 2 GiB or 10% of total VRAM and scale the required headroom with image count; they are not allocation predictions or an OOM guarantee. Cold-model loading and actual vision buffers have not been calibrated. llama.cpp users select a static quality tier; actual backend image token limits remain in their Prefill Profile.

## Optional local VRAM Cleanup

The new Director-owned `H3 Director VRAM Cleanup (obvpm)` reuses the established ComfyUI model-unload/cache-release helper. It passes the reference context unchanged and is connected between Context Prepare and Request Builder, so cleanup precedes the budget decision and the Analyst request. The `enabled` toggle can disable it. No third-party cleanup package is required. The legacy VRAM Handoff node remains registered for old workflows; do not activate both in a single analysis branch. The external VRAM-Cleanup node can still be used manually, but no external node is required by these examples. An explicit remote environment or non-loopback Ollama URL skips local cleanup. No attempt is made to unload models in the external LLM server; normal backend residency controls remain independent.

| Workspace | Default |
|---|---|
| Native Ollama | Ollama Local / Auto / Adaptive, cleanup enabled; switch to Ollama Remote for remote servers. |
| OBVPM llama.cpp | llama.cpp Local / Generic / Balanced, cleanup enabled. Choose the appropriate family manually. |
| OpenAI-compatible | Remote / Custom / Disabled, no cleanup node. |
| Vanilla | Existing workspace unchanged; legacy Handoff and original vision caps retained. |

Local cleanup is helpful on a shared GPU, but can be unnecessary on separate GPUs. Materialized analysis continues to gate the upstream request and cleanup. Changes in connected profiles, options and cleanup controls mark the capture stale; they do not reopen the materialized gates automatically.

## Native Ollama workspace

Requires [craftingmod/ComfyUI-llama-multimodal](https://github.com/craftingmod/ComfyUI-llama-multimodal) with native Ollama ImageList nodes and frontend built. Both passes share Connectivity, use separate Options, thinking off, enabled fixed seed 42, context 49152, Analyst JSON format / output budget 8192 / keep_alive 5m, Composer text / output budget 4096 / unload after response. Model and server must be configured; no credentials or real model identifier are embedded. The saved sampling options are the general baseline, not a model-specific recommendation. Adjust context to hardware/runtime capabilities. The reviewed generator sends one ordered image list to `/api/chat`; actual modality order and tokenization are server-side. No undocumented vision token parameter is injected.

`View Status` reports the last captured effective vision family, tier, image count, pixel limits, reason and available VRAM measurement when applicable. It describes that analysis, not a continuously updated GPU reading.

## Verification

- 342 selected Python tests: 341 passed, 1 skipped. The release runner retains its nine documented superseded-workflow exclusions. New tests cover metadata/name detection, remote no-probe bypass, cold/resident/partial/context mismatch cases, explicit quality tiers, optional cleanup, actual Picture and boundary count, image sizing and portable graph dependencies.
- Both native Ollama and OpenAI/llama.cpp Core tests passed. All eight web JS modules passed syntax checks. No claim is made about older standalone frontend fixtures not rerun here.
- Local ComfyUI frontend import, real Ollama calls and CUDA cleanup/headroom behavior have not been exercised. Adaptive thresholds require real-machine validation. The separate speaker-normalization backlog and per-pass metrics UI remain deferred.
