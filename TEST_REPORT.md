# Verification — v0.7.1 (dev5 acceptance baseline)

- Input: actual v0.7.1-dev4 ZIP and the maintainer-accepted `H3-Director-Portable-OBVPM-Ollama-revised.json`; native llama.cpp graphs restored from dev2 and laid out in the accepted outer-workspace style. The accepted Ollama graph has identical node geometry, group bounds, links and non-note widget values. Only metadata and notes were revised.
- Selected Python run: **342 tests, 341 passed, 1 skipped, 0 failures or errors**. `python tests/run_release_rc1.py`. The nine historical workflow assertions excluded by this runner remain excluded. Current workflow assertions have been updated to verify deferred Vision Budget integration, the internal Handoff, and current metadata, rather than the obsolete dev4 external nodes.
- Nine selected frontend scripts passed: `test_dev14_metadata.cjs`, `test_hunt_guard_frontend.cjs`, `test_rc24_request_builder_frontend.cjs`, `test_v063_fixed_sockets_frontend.cjs`, `test_aux_id_dev12b.cjs`, `test_dev15b_metadata.cjs`, `test_vanilla_rc1.cjs`, `test_openai_core.cjs`, `test_ollama_core_dev3.cjs`. All eight web modules passed `node --input-type=module --check`. The two actual-graph Core tests verify model/endpoint setup diagnostics and that missing connections still report a compatibility error. Older broad frontend fixtures were not certified by this selected run.
- All four examples passed bidirectional root/subgraph link validation, version checks, open materialization gates, unconfigured model paths/IDs, and Auto-Approve OFF checks. Additional static layout checks found no overlapping node rectangles and only Recipe Prompt in its restore group. Known private history, prepared-for state, and personal model/name/path markers are absent. No Pro workflow is included. Note rendering and actual ComfyUI import require local acceptance.
- No live ComfyUI, GPU or remote API inference was performed in this container. The maintainer has reported successful local Ollama use with the accepted layout, but the complete dev5 build has not yet been live-tested by the maintainer. Official OpenAI service testing remains open. Adaptive VRAM detection is not enabled in the supplied workspaces.

## Final packaging verification (2026-12-12)

- Updated release documentation, package version and Director workflow metadata to 0.7.1. Runtime Python, JavaScript and skill files are unchanged from dev5. Re-ran the selected suite: 342 tests, 341 passed, one skipped, no failures or errors; all nine selected frontend scripts and eight JavaScript syntax checks passed. The existing historical test exclusions remain. Clean installation and real backend inference are still pending.

## Remaining acceptance checks

1. Import all four workspaces; inspect Core and notes. Configure the local models, verify the expected missing-model status resolves, and run a neutral DIRECT test.
2. Verify Core ON / Shot OFF re-composes without re-analysis; frozen Shot permits native generation without LLM execution. Verify native OBVPM hunting with the required upstream fix where applicable.
3. For the experimental API workspace, verify the static setup status and await community live-service feedback. Do not treat successful mock HTTP tests as certification of a specific provider.

---

# Release verification — v0.7.0

- Input archive: H3_director_installed.tar.gz. All seven installed dev15d patch-manifest SHA256 after-hashes matched before consolidation. Main and separate development character_contract.py were identical.
- Runtime merge: 17 node classes registered with matching display-name keys. Original node identifiers are retained; compact standalone builder receives a new internal identifier to avoid socket-index changes on existing graphs.
- Selected Python test run: 308 executed, 307 passed, 1 skipped, 0 failures/errors (Python 3.13, CPU torch). Includes new compact/legacy equivalence, registration and both workspace graph checks; existing RefMod, reference, dialogue, audio metadata, boundary and vision budget tests. Nine older example/metadata assertions were excluded because they target the superseded v0.6.6 single-workspace structure (listed in tests/run_release_rc1.py). Obsolete incremental installer/rollback tests were not carried over as runtime tests. The original broad run before these exclusions had 2 failures and 7 errors, all nine corresponding to the superseded example assertions. Historical tests remain in the test source for future audit.
- JavaScript: seven selected frontend scripts passed (version metadata, hunt guard, original dynamic sockets, fixed sockets, Prepare aux-id, bundle labels, new compact history). All eight runtime JS files passed ES-module syntax checks. The old broad frontend run also contained nine failing scripts, primarily older VM harnesses which only strip the first import and/or expect the old example. These are NOT counted as passed or as fully audited; the historical harness failures remain excluded from the selected frontend verification.
- Both portable JSON files parse and all root/subgraph links are checked in both directions. Vanilla 37 links; OBVPM 40 links. Model paths empty, both gates and Auto-Approve off. Native KJNodes Get/Set remain in OBVPM only. No live ComfyUI, GPU, LLM or H3 video generation was performed in the test container. The maintainer subsequently reported successful local acceptance of RC.1 with no observed errors.
- Prompt skills and manifests unchanged from the verified dev15d installation. The separate native OBVPM partial-execution hotfix is not included or modified.

Run the selected Python checks from the package with `python tests/run_release_rc1.py`. For the selected frontend scripts use Node.js and the filenames listed above (test_dev14_metadata.cjs, test_hunt_guard_frontend.cjs, test_rc24_request_builder_frontend.cjs, test_v063_fixed_sockets_frontend.cjs, test_aux_id_dev12b.cjs, test_dev15b_metadata.cjs, test_vanilla_rc1.cjs).

## Final release verification (2026-12-10)

- Compared every runtime Python, JavaScript and skill file to the accepted RC.1 ZIP: all 77 files are byte-for-byte identical. The dev15d internal policy identity is retained deliberately.
- Updated package and Director workflow version metadata to 0.7.0; updated the tutorial links and release documentation; added the maintainer's current screenshot. Updated the release workspace test's expected version accordingly.
- Re-ran the selected Python suite: 308 executed, 307 passed, 1 skipped, 0 failures/errors. Re-ran all seven selected JS scripts and eight ES-module syntax checks successfully. Both portable workspace link checks passed (37 Vanilla / 40 OBVPM).
- The historical test exclusions and limitations above remain applicable. The release packaging change is not a new live-inference test.
