# Roadmap — after v0.7.3

The following are planned development directions, not release commitments.

## v0.8.0 — Advanced Audio Awareness

Build on OBVPM's native audio, transcription/lyrics and timing facilities where available, retaining the existing two-pass Analyst/Composer architecture. Explore native audio references, word alignment and intelligent use of `{{words}}`, natural-language triggers, speech/lyrics/music/effects distinctions, audio authority and synchronization. The Director should not invent unknown audio characteristics or duplicate native timeline functionality. Direct acoustic analysis is not part of v0.7.0.

## Later development

- Revisit optional Vision Budget profiles and Adaptive VRAM detection with real GPU measurements and a Core-friendly architecture.

- Props and wardrobe references, richer reference roles and further visual RefMod integration.
- Nonlexical vocal fidelity and broader dialogue/continuity regression coverage.
- Backend-agnostic Core diagnostics and workflow compatibility ([issue #2](https://github.com/Jinx138/obvpm-h3-director/issues/2)).
- Continue observing shot-scoped restore, project history and manual approval in real projects; OBVPM remains authoritative for timeline state and native generation.
- Evaluate optional temporal fidelity diagnostics only if real use justifies them; preserve user-directed coordination and creative freedom. No automatic temporal rewrite is enabled.

Preserve creative autonomy, current reference authority, strict validation, native hunting and practical local context budgets. Simultaneous speech realization and audio quality remain model-dependent.
