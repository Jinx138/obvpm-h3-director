# OpenAI-compatible Director workspace (experimental)

The OpenAI-compatible generator adapts [lludlow's PR #3](https://github.com/Jinx138/obvpm-h3-director/pull/3) to the current OBVPM bundle architecture. The official OpenAI API has **not been tested by the maintainer, who does not have API access**. The transport has automated mock-server tests; real service/model compatibility is not certified. Local development with an OpenAI-compatible server is not proof of official API compatibility. Community feedback is welcome.

## Configure the portable workflow

Open `examples/H3-Director-Portable-OBVPM-OpenAI.json`, restore the OBVPM inputs and connect Recipe Prompt as described in its Quick Start note. Open the Core subgraph and configure both `H3 Director OpenAI-Compatible Generate (obvpm)` nodes. No actual model ID or credentials are shipped.

| Endpoint | Example `base_url` |
| --- | --- |
| LM Studio (default) | `http://localhost:1234/v1` |
| Ollama compatibility endpoint | `http://localhost:11434/v1` |
| Official OpenAI API | `https://api.openai.com/v1` |

Use the exact model identifier available to your server/account (`GET /v1/models`). Pass #1 must support images; Pass #2 is text-only. Configure server context length independently of output limits. Thinking/reasoning and supported sampling fields depend on the chosen model and provider. A blank required model ID displays `FAIL · Model not configured`; an empty endpoint displays `FAIL · Endpoint not configured` when model IDs are set and the Core wiring is otherwise compatible. These are configuration diagnostics, not a live backend test.

## Suggested first test with the official OpenAI API — untested

Obtain an [API key](https://platform.openai.com/api-keys) and configure API billing. [API usage and ChatGPT subscriptions are billed separately](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform). The following is a proposed starting configuration, not a tested or guaranteed combination. [GPT-4.1](https://developers.openai.com/api/docs/models/gpt-4.1) supports image inputs and Chat Completions; confirm the model is available for your account.

| Widget | Analyst | Composer |
| --- | --- | --- |
| `base_url` | `https://api.openai.com/v1` | same |
| `model` | `gpt-4.1` | `gpt-4.1` |
| `api_key_env` | `OBVPM_DIRECTOR_API_KEY` | same |
| `max_tokens` | 8192 | 4096 |
| `temperature` | 0.45 | 0.50 |
| `seed` | -1 | -1 |
| `timeout_seconds` | 240 | 240 |
| `extra_body` | `{}` | `{}` |

Seed -1 omits the seed parameter. If an endpoint requires `max_completion_tokens`, set it in `extra_body`; the generator will omit the older `max_tokens` field. Other model-specific parameters may be necessary. Do not assume that every OpenAI-compatible model supports every option. Use neutral test scenes and non-private reference images for initial tests.

### Credentials

Set both variables in the environment of the ComfyUI process before starting it. For example, from a Bash-compatible launch shell:

```bash
read -rsp 'OpenAI API Key: ' OBVPM_DIRECTOR_API_KEY
echo
export OBVPM_DIRECTOR_API_KEY
export OBVPM_DIRECTOR_API_KEY_ORIGIN='https://api.openai.com'
# Launch ComfyUI from this same environment.
```

The widget `api_key_env` holds the variable name, never the key itself. Dedicated `OBVPM_DIRECTOR_API_KEY[_PROVIDER]` names and companion `_ORIGIN` variables are supported. Example: `OBVPM_DIRECTOR_API_KEY_OPENROUTER_ORIGIN=https://openrouter.ai`, `api_key_env=OBVPM_DIRECTOR_API_KEY_OPENROUTER`, `base_url=https://openrouter.ai/api/v1`. Leave the key variable widget blank for unauthenticated local servers. Remote credentials require HTTPS; HTTP is allowed for loopback. Do not put keys in JSON, URLs, screenshots or logs. The key is scoped to the configured endpoint origin. Do not execute untrusted workflow files.

## Behavior and limitations

- Both prompts and the Analyst's ordered image references are sent to the configured server. Images are encoded as JPEG data URLs in one non-streaming Chat Completions request. One image per Picture; composite sheets are supported, multi-frame batches are rejected. RefMod semantics remain in Context Prepare.
- No redirects or automatic POST retries. Incomplete/truncated/filtered/tool-call responses and unclosed thinking blocks raise errors rather than pass incomplete output to the Director. The socket timeout is not a guaranteed wall-clock deadline. API requests can incur charges; do not assume cancellation of a local request cancels server-side work.
- `extra_body` cannot override messages, model, stream, seed, temperature, max_tokens or n. It can provide provider-specific options. No automatic server-side unload operation is invoked. The portable Core has no local VRAM Handoff; manage residency yourself when using a server on the same GPU.
- Provider privacy, logging, safety policies, rate limits and actual model capability remain external to the Director. Only use trusted endpoints. Server-side context limits are independent of Director image sizing. The Director uses the original client-side vision caps; the new adaptive budget integration is deferred.

## Local acceptance and feedback

Configure both model IDs, then run DIRECT with both gates open and a neutral test scene. Check Pass #1 direction, final prompt and Validator. With Core ON / Shot OFF, change Composer seed and verify only Pass #2 executes. With both gates ON, verify native generation does not re-run the LLMs. If using an affected OBVPM Timeline version, follow the separate [Partial Execution Hotfix](https://github.com/Jinx138/obvpm-h3-director/tree/main/hotfixes) instructions. Report backend/model, Director/ComfyUI/frontend/Timeline versions and relevant sanitized error messages; do not share API keys or private inputs.

The official OpenAI endpoint remains an open community test, not a release-certified backend. See [TEST_REPORT.md](TEST_REPORT.md) for automated test scope.
