# Verification — v0.7.4 (2026-12-27)

- Public baseline: `e087d3fd6ccac1e99a5ed9539a37cfd0c0bb9424` (v0.7.3).
- The installed, maintainer-accepted `director_state.js` and `validator.py` matched the three exact hotfix transformations before consolidation. The release adds optional transport discovery and a guarded legacy fallback; this release-only adaptation is tested by the targeted frontend harness.
- Full Python suite: Ran 373 tests in 1.949s; OK (skipped=1).
- Current frontend runner: PASS 15 current frontend scripts; 9 ES-module syntax checks. Includes raw/legacy Phase A and job-correlated materialization tests; historical excluded VM fixtures remain excluded.
- Chromium layout: Not rerun (unchanged layout; optional Playwright fixture).
- Maintainer acceptance: native H3 Prompt viewer and Recipe metadata, clip restore, upscale under 020, ComfyUI 0.50.0 DIRECT, Extend and repeated speaker changes. No independent live inference in the packaging process. Optional prompt filtering, every older Timeline build, all LLM backends and every browser are not certified.
- No native OBVPM files, private workflows or additional model dependencies packaged.

---

# Verification — v0.7.3 (2026-12-22)

## Provenance and release scope

- Starting point: published `h3-obvpm-director-v0.7.2.zip`, SHA256 `9dead0e95299942034bdce44e52ee4b6f0d3ac692c947447112b853407685a6d`. GitHub main was checked at `161d3343fa92c500124a40666d9d174a81d6c302` during preparation.
- Reconstructed dev1 through dev13 in order from the original guarded development installers. The final dev13 `--check` verified its 12 patch files and 46 baseline guards. Captured hashes of all 82 active runtime Python, JavaScript and skill files; these are unchanged during release consolidation. The internal prompt-policy identifier and interchange schema versions are retained intentionally; manifest hashes identify the exact skills.
- The maintainer reported successful local testing of dev12 and subsequently dev13, including a deliberately swapped dialogue speaker that was correctly rejected. This is maintainer acceptance of the runtime, not independent certification of every example or backend.
- Release-only changes: package version 0.7.3, the four portable example versions and notes, `Director Engine [restore]` in the three OBVPM examples, public documentation and release test metadata. No runtime edits after dev13. No native Timeline code, private workflows, development backups, project data, or model weights are packaged.

## Automated checks performed on the consolidated source

- **365 Python tests: 364 passed, one skipped, zero failures/errors** — `python tests/run_release_rc1.py`. The added workspace test checks group membership and absence of saved project/approval/snapshot data. The historical skip in the reference authority suite remains unchanged. Includes the dev13 dialogue segmentation and speaker-alias tests (including negative cases), project history persistence, identity and queued-project tests, existing continuity/vision/audio/RefMod tests and the four public workspace contracts.
- **14 current frontend scripts passed** — `node tests/run_release_v073.cjs`. This includes the existing 12 current suites and the two dev13 targeted project-history and manual-approval suites. Nine ES-module syntax checks passed. The history suite exercises navigation, save/delete, isolation, late results/reads, revision conflicts, legacy archive and import; the approval suite exercises explicit Apply, cancellation, retained FAIL, edited prompt and restored proof.
- **Chromium layout regression passed** — `python tests/test_director_fixed_grid_dev2b.py`. Old toolbar 115 px, fixed toolbar 26 px at both heights, prompt area gains 360 px, Core rows 42/26/26 px, narrow history toolbar wraps to 52 px; unmount/remount and scope checks passed.
- **Four public workspaces**: root and nested bidirectional links, node registration, semantic versions, empty saved state and credentials, unconfigured model paths/IDs, open materialization gates and Auto-Approve OFF. Compared to the v0.7.2 examples: only Director version metadata, Markdown instructions, and the intended outer restore group names change. Recipe remains alone in its restore group. No internal restore group is introduced.
- The current frontend runner retains the same nine historical VM-harness exclusions documented below for v0.7.2; those scripts are not represented as passed. Earlier dev10–dev12 development-only harnesses were not part of the retained public regression runner and were not rerun here. The runtime changes from those patches were reconstructed and hash-checked, and the maintainer tested them in the live workflow.

## Boundaries of verification

No live ComfyUI inference, GPU rendering, native project restore, or external LLM API call was performed in the packaging container. Browser integration and actual sidecar persistence were exercised by the maintainer during development, not independently re-tested on every backend after packaging. The official OpenAI API remains untested. The separate OBVPM partial-execution hotfix may still be necessary on affected versions; native Timeline and audio engines are unchanged. Prompt validation is not a guarantee of generated video or audio quality.

---

# Verification — v0.7.2 release candidate (2026-12-15)

## Source and scope

- Source: maintainer's actual installed Director exported as `obvpm-director-072-source-review.zip`. All 173 manifest entries match size and SHA256. The installed `web/director_state.js` matches the live-confirmed queue hotfix exactly (`1fe162dccaf26a06a87a3e0b84b8a922d46a002017b3a6739af04c1e31bfd881`).
- Compared exported runtime Python and web module Git blob hashes against public v0.7.1 (`f31714d74cad71996e213c051834e65a78bba9fe`): the Python runtime matched the release before the RefMods-OFF fix; the local frontend changes were retained. No prompt skill, Validator, backend or native Timeline changes were introduced during consolidation. The original MIT license is byte-identical to public v0.7.1 and retained under `LICENSES/MIT.txt`.
- New runtime changes during consolidation: `context_prepare.py` and `web/context_prepare.js` only. Backend inspection still collects warnings from the raw stack, but disabled RefMods are excluded from effective UI rows; the frontend hides disabled/stale RefMod previews and refreshes the current map. Saved historical shot mapping and native H3 weights are unchanged.
- The four current portable examples preserve their graph wiring, node IDs and executable settings. Metadata and instructional notes updated. The unchanged historical 0.6.6 Core workspace was moved to `tests/fixtures`, which is excluded by `.comfyignore` from Registry builds. Current and historical Python assertions now target the appropriate graphs; corrected obsolete profile/type/version assertions, not runtime settings. No private supporter workflow included.

## Automated checks

- Full Python suite: **354 tests, 353 passed, 1 skipped, 0 failures/errors**. All nine previously excluded historical assertions are now run. The one unchanged skip is the retired synthetic fixture in `test_reference_authority_v064.py` (no current live reproduction). Python 3.13 / CPU Torch; no LLM inference or H3 rendering. `python tests/run_release_rc1.py`.
- RefMods-OFF regression: both Context Prepare variants, mixed or RefMod-only input, real JPEG previews, native Picture-only equivalence, audio warnings, re-enable after JSON round-trip, and unchanged native stack. Frontend regression covers both variants, immediate stale-preview suppression, an already opened Current Reference Map, Copy Reference Map, preservation of saved shot view and editor state, and re-execution after re-enable.
- JavaScript: **12 current test scripts passed** (`node tests/run_release_v072.cjs`). The included queue regression has **14 cases** using the actual runtime functions with simulated queue/API/events, including cancelled pending jobs, lost events, partial submissions, request errors, fresh capture guards and duplicate click protection. All **9 web modules** passed ES-module syntax checks.
- Chromium/Playwright layout fixture: toolbar height before patch 115 px, fixed at 26 px at both node heights; prompt gains 360 px; Core rows 42/26/26 px; narrow history toolbar wraps to 52 px; unmount/remount and scope checks passed. `python tests/test_director_fixed_grid_dev2b.py`. This exercises the frontend-style CSS grid, not a full ComfyUI session.
- Static public-workspace checks: bidirectional root/subgraph links, node registration, stable IDs/sockets, SemVer, open gates, Auto-Approve OFF, empty direction/Recipe/snapshot/shot state, no stored history/reservations, unconfigured model paths/IDs/credentials, loopback defaults and known private markers absent.
- Historical broad JS audit: nine old fixtures (`test_core_dev12.cjs`, `test_dev16_ui.cjs`, `test_direct_local.cjs`, `test_rc25_recipe_frontend.cjs`, `test_rc25b2_root_frontend.cjs`, `test_rc25b_reservation_frontend.cjs`, `test_reference_frontend.cjs`, `test_reset_frontend.cjs`, `test_v061_history_frontend.cjs`) still fail their legacy VM import stripping on multi-import modules. They were not counted as passed; current targeted suites cover many, but not necessarily all, of their former assertions. No new runtime failure inferred solely from the old harnesses.

## Remaining acceptance checks

1. Install the entire candidate in the maintainer's ComfyUI, restart and hard-refresh Firefox. Verify fresh install/import and an existing workflow update. Test both canvas modes and local Core backends, especially entity cards and RefMods OFF → ON with Execute Node.
2. Repeat cancelled/pending-deleted x2 Seed Hunt and subsequent DIRECT without refresh. Test manual review and Auto-Approve, frozen Recipe replay, Extend/Prepend/Bridge and preserved native generation/hunt safeguards.
3. The separate native OBVPM audio-clock hotfix was live-confirmed, but is not part of this package. Native RefMod-picker issues are upstream; Director OFF never changes native weights.
4. Full live ComfyUI acceptance and official OpenAI API inference have not been performed in this container. Do not tag/publish before maintainer approval.

---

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
