// H3-DIRECTOR-CONTEXT-DEV07
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { directorUI } from "./director_ui.js";

// H3-DIRECTOR-OBVPM-COMPAT-DEV13. Frontend only. Native queue/hunting unchanged.
// A native full queue serializes the Recipe literal before execution. Prepare
// the prompt in a targeted job, await its exact success, then queue normally.
// Optional OBVPM 0.7.x single-job transport; never require OBVPM in Vanilla.
async function directorTimelineRawQueue() {
    const beforeAppQueue=app.queuePrompt, beforeApiQueue=api.queuePrompt;
    const standard=new URL("../comfyui-obvpm-timeline/h3_tl_queue.js", import.meta.url).href;
    const loaded=(globalThis.performance?.getEntriesByType?.("resource") ?? [])
        .map(e=>e.name).filter(url=>{
            try {
                const candidate=new URL(url);
                return candidate.origin===new URL(standard).origin &&
                    /\/extensions\/[^/]+\/h3_tl_queue\.js$/.test(candidate.pathname);
            } catch (_) {return false;}
        });
    const candidates=[...new Set(loaded)];
    if(candidates.length>1) throw new Error("Multiple Timeline queue modules; keep one OBVPM Timeline installation");
    let timelineQueue=null;
    try {timelineQueue=await import(candidates[0]??standard);}
    catch (error) {console.warn("[OBVPM Director] Raw Timeline transport unavailable; using guarded legacy queue",error);}
    if(app.queuePrompt!==beforeAppQueue || api.queuePrompt!==beforeApiQueue)
        throw new Error("Timeline queue module was not already loaded; reload before retrying");
    return typeof timelineQueue?.tlQueuePromptRaw==="function" ? timelineQueue.tlQueuePromptRaw : null;
}

const AUTO_APPROVE_KEY = "director_auto_approve_v1";
let directorOneRun = null;

function autoApproveEnabled(editor) {
    return editor?.properties?.[AUTO_APPROVE_KEY] !== false;
}
function gatePlan(editor) {
    const snapshots=directorReachable(editor,true).filter(isAnalysisSnapshotNode);
    const frozen=isFrozen(editor), approve=autoApproveEnabled(editor);
    if (frozen) return approve ? "Generate with Recipe" : "Frozen · no execution";
    if (snapshots.length!==1) return "Check Analysis Snapshot connection";
    const action=isFrozen(snapshots[0]) ? "Recompose" : "Analyze + Compose";
    return action+(approve?" + Generate":"");
}
function planKey(editor) {
    const snapshots=directorReachable(editor,true).filter(isAnalysisSnapshotNode);
    return JSON.stringify([isFrozen(editor),autoApproveEnabled(editor),snapshots.map(n=>[n.id,isFrozen(n)])]);
}
function oneRunStatusColor(text) {
    if (/^Stopped\b/i.test(text) || /\b(?:FAIL|failed|error|interrupted)\b/i.test(text)) return "#ff7777";
    if (/^Warning\b|\bunknown\b|^Auto-Approve skipped/i.test(text)) return "#e4be69";
    if (/^(Running|Queued|Generating)\b/i.test(text)) return "#80baff";
    if (/^(Done|Auto-Approved)\b/i.test(text)) return "#8cce96";
    return "";
}
function oneRunStatus(editor, text) {
    const w=widgetOf(editor,"Status");
    if (w) {
        // Native text widget: do not introduce a second flexible DOM grid row.
        const symbol = {"#ff7777":"🔴", "#e4be69":"🟡", "#80baff":"🔵", "#8cce96":"🟢"}[oneRunStatusColor(text)] ?? "";
        w.value = symbol ? `${symbol} ${text}` : text;
        editor?.setDirtyCanvas?.(true,true);
        app.graph?.setDirtyCanvas?.(true,true);
    }
    editor.__directorPlanKey=planKey(editor);
    console.info(`[OBVPM Director] ${text}`);
}
function syncExecutionPlan(editor,force=false) {
    if (!widgetOf(editor,"Status") || editor.__directorQueuePending || editor.__directorNativeRun) return;
    if (force || editor.__directorPlanKey!==planKey(editor))
        oneRunStatus(editor,"Ready · "+gatePlan(editor));
}
function attachAutoApprove(editor) {
    if (widgetOf(editor,"auto_approve")) return;
    const w=editor.addWidget("toggle","auto_approve",autoApproveEnabled(editor),v=>{
        editor.properties ??= {};
        editor.properties[AUTO_APPROVE_KEY]=v===true;
        syncExecutionPlan(editor,true);
        editor.graph?.change?.();
    },{serialize:false});
    if(w){w.serialize=false;w.options={...w.options,serialize:false};}
    directorWidgetTip(w, "ON: fresh PASS/WARNING can apply Recipe and generate; FAIL stops. OFF: review and apply manually. A materialized shot with Auto-Approve OFF does not execute on DIRECT.");
    putWidgetAfter(editor,"auto_approve","materialized");
    putWidgetAfter(editor,"▶ DIRECT","auto_approve");
    // Keep Status in the native widget stack. Only the prompt needs flexible height.
    const status=editor.addWidget("text","Status","Ready",null,{serialize:false,readOnly:true});
    if(status){status.serialize=false;status.disabled=true;status.options={...status.options,serialize:false,readOnly:true};}
    directorWidgetTip(status, "Shows the next execution plan or current DIRECT result; not a new validation by itself.");
    putWidgetAfter(editor,"Status","▶ DIRECT");
    syncExecutionPlan(editor,true);
}
function syncAutoApprove(editor) {
    const w=widgetOf(editor,"auto_approve");
    if(w)w.value=autoApproveEnabled(editor);
    syncExecutionPlan(editor,true);
}
function topLevelEditor(editor, graph=app.graph) {
    return !!graph && graph === app.graph && graph.getNodeById?.(editor.id) === editor;
}
function uniqueRecipe(graph) {
    const nodes = (graph?._nodes ?? []).filter(isRecipePromptNode);
    return nodes.length === 1 && widgetOf(nodes[0], "prompt_text") ? nodes[0] : null;
}
// Exact class IDs: pre-0.6.0 and 0.6.0+. Do not match Timeline Refs,
// Inpaint or other timeline-looking classes by a prefix.
function isObvpmClass(n, id) {
    return [n?.type, n?.comfyClass].some(v => v === id || v === `${id} (obvpm)`);
}
function isTimelineNode(n) { return isObvpmClass(n, "H3Timeline"); }
function isNativeHuntNode(n) {
    return isObvpmClass(n, "H3SeedHunt") || isObvpmClass(n, "H3FirstStageHuntPro");
}
function timelineMode(graph) {
    // Zero timelines is valid Vanilla. Ambiguous or nested timelines are
    // not Vanilla and must not silently bypass OBVPM's existing safeguards.
    const seen=new Set(), found=[];
    function walk(g) {
        if(!g||seen.has(g))return;
        seen.add(g);
        for(const n of g._nodes??[]) {
            if(isTimelineNode(n))found.push({node:n,graph:g});
            if(n.subgraph)walk(n.subgraph);
        }
    }
    walk(graph);
    if(found.length===0)return {mode:"vanilla",timeline:null};
    if(found.length===1&&found[0].graph===graph)return {mode:"obvpm",timeline:found[0].node};
    return {mode:"ambiguous",timeline:null};
}
function uniqueTimeline(graph) { return timelineMode(graph).timeline; }
function isFrozen(node) { return widgetOf(node,"materialized")?.value === true; }
function canAutoApprove(state) {
    return state?.materialized === true && typeof state.shot_h3_prompt === "string" && !!state.shot_h3_prompt.trim() &&
        ["PASS","WARNING"].includes(validationOutcome(state.shot_validation).state);
}
function writeApproved(editor, state, recipe, timeline) {
    if (!canAutoApprove(state) || !recipe || !topLevelEditor(editor) || !autoApproveEnabled(editor)) return false;
    const prompt = state.shot_h3_prompt;
    if (widgetOf(editor,"shot_h3_prompt")?.value !== prompt || !isFrozen(editor)) return false;
    const w = widgetOf(recipe,"prompt_text");
    if (!w) return false;
    if (w.value !== prompt) setRecipeText(recipe,prompt,`Auto-Approve from Shot Editor #${editor.id}`);
    if (w.value !== prompt) return false;
    const active = timeline && timelineReservationState(timeline);
    if (active?.selected) markPreparedRecipe(recipe,timeline,active.key);
    reservationArmed.delete(recipe);
    oneRunStatus(editor,"Auto-Approved · Recipe updated");
    return true;
}
// Fresh captures outside the explicit DIRECT transaction retain dev11 behavior.
// A materialized replay (including manual Recipe edits) is never re-approved.
function handleFreshApproval(editor,state,wasFrozen) {
    if (wasFrozen || state?.materialized !== true) return;
    // During one-run the exact job success handler owns the commit, not an
    // uncorrelated onExecuted callback from another job or earlier take.
    if (directorOneRun) return;
    if (!autoApproveEnabled(editor)) {autoCommitNewRecipe(editor,state,wasFrozen);return;}
    if (!canAutoApprove(state)) {oneRunStatus(editor,"Auto-Approve skipped · validation FAIL/unknown or empty prompt");return;}
    const recipe=uniqueRecipe(app.graph);
    if (!recipe || !topLevelEditor(editor)) {oneRunStatus(editor,"Auto-Approve skipped · no unique top-level Recipe");return;}
    writeApproved(editor,state,recipe,uniqueTimeline(app.graph));
}

// Snapshot the semantic timeline and native hunt controls. Ignore only the
// transient queue-time plan and draft, not pin identity, duration or count.
function stableTimelineValue(value) {
    if (typeof value !== "string") return value;
    try {
        const d=JSON.parse(value);
        if (!d || typeof d !== "object" || Array.isArray(d)) return value;
        delete d.next_draft;
        if (d.next && typeof d.next === "object") delete d.next.plan;
        delete d.plan;
        return JSON.stringify(canonical(d));
    } catch (_) {return value;}
}
function primitiveControls(node, timeline=false) {
    return (node?.widgets ?? []).filter(w => w.options?.serialize !== false && w.serialize !== false &&
        w.type !== "button" && w.kind !== "button" && ["string","boolean","number"].includes(typeof w.value))
        .map(w => [w.name,timeline && ["sequence","pin_state"].includes(w.name) ? stableTimelineValue(w.value):w.value]);
}
function generationSignature(graph,timeline) {
    if(!timeline) {
        // No Timeline controls to compare. Guard the top-level wiring and
        // node modes, not LLM seed widgets which can change after queueing.
        return JSON.stringify(["vanilla",(graph?._nodes??[]).map(n=>[
            n.id,n.comfyClass??n.type,n.mode??null,
            (n.inputs??[]).map(i=>[i.name,i.link??null])])]);
    }
    const hunts=(graph?._nodes ?? []).filter(isNativeHuntNode);
    // In 016 the edited track is a UI property, independent of next.track.
    // A track switch alone must invalidate an in-flight DIRECT transaction.
    return JSON.stringify([timeline.id,timeline.properties?.obvpm_tl_next_sel===true,
        timeline.properties?.obvpm_tl_tracks?.active ?? null,primitiveControls(timeline,true),
        hunts.map(n=>[n.id,primitiveControls(n)])]);
}
function contextStillMatches(tx) {
    const environment=timelineMode(tx.graph);
    return topLevelEditor(tx.editor,tx.graph) && uniqueRecipe(tx.graph)===tx.recipe &&
        environment.mode===tx.mode && environment.timeline===tx.timeline && autoApproveEnabled(tx.editor) &&
        generationSignature(tx.graph,tx.timeline)===tx.signature &&
        widgetOf(tx.recipe,"prompt_text")?.value===tx.recipeBefore;
}
async function queueIsIdle() {
    if (typeof api.getQueue !== "function") throw new Error("Native queue status API unavailable");
    const q=await api.getQueue({throwOnError:true});
    if (!Array.isArray(q?.Running)||!Array.isArray(q?.Pending)) throw new Error("Unrecognized queue status");
    return q.Running.length===0 && q.Pending.length===0;
}
async function waitForIdle() {
    // The success message can precede the removal of its completed job.
    for (let i=0;i<12;i++) {
        if (await queueIsIdle()) return true;
        await new Promise(resolve=>setTimeout(resolve,250));
    }
    return false;
}
function capturedShot(detail,editorId) {
    if (String(detail?.node)!==String(editorId)) return null;
    const raw=detail?.output?.director_shot_state;
    if (!raw) return null;
    try {const v=Array.isArray(raw)?raw[0]:raw;return typeof v==="string"?JSON.parse(v):v;}
    catch (_) {return null;}
}

// Reconcile accepted prompt IDs even if a pending job was deleted without a
// terminal WebSocket event. Only poll while a Director-owned job is open.
const DIRECTOR_JOB_POLL_MS = 3000;
async function directorJobJSON(path) {
    const controller = new AbortController();
    const timer = setTimeout(()=>controller.abort(), 8000);
    try {
        const response = await api.fetchApi(path, {cache:"no-store", signal:controller.signal});
        if (!response.ok) throw new Error(`HTTP ${response.status} for ${path}`);
        return await response.json();
    } finally { clearTimeout(timer); }
}
function directorQueueIds(q) {
    if (!Array.isArray(q?.queue_running) || !Array.isArray(q?.queue_pending))
        throw new Error("Unrecognized /queue response");
    const ids = new Set();
    for (const row of [...q.queue_running, ...q.queue_pending]) {
        if (!Array.isArray(row) || typeof row[1] !== "string" || !row[1])
            throw new Error("Unrecognized /queue entry");
        ids.add(row[1]);
    }
    return ids;
}
function directorHistoryOutcome(record) {
    const st = record?.status;
    const messages = Array.isArray(st?.messages) ? st.messages : [];
    if (messages.some(m=>m?.[0]==="execution_interrupted")) return "execution_interrupted";
    if (st?.status_str==="error" || messages.some(m=>m?.[0]==="execution_error")) return "execution_error";
    if ((st?.status_str==="success" && st?.completed===true) ||
        messages.some(m=>m?.[0]==="execution_success")) return "execution_success";
    return null;
}
function monitorDirectorJobs(ids, terminal, notify) {
    let closed=false, timer, inFlight=null, warned=false;
    const missingSince=new Map();
    async function reconcile() {
        const open=[...ids].filter(id=>!terminal.has(id));
        if(closed || !open.length)return;
        let active;
        try {active=directorQueueIds(await directorJobJSON("/queue"));}
        catch(error) {
            missingSince.clear();
            if(!closed&&!warned)console.warn("[OBVPM Director] Queue reconciliation unavailable; retaining job lock",error);
            warned=true;return;
        }
        if(closed)return;
        warned=false;
        for(const id of open) {
            if(closed)return;
            if(terminal.has(id)||active.has(id)){missingSince.delete(id);continue;}
            let history;
            try {
                history=await directorJobJSON("/history/"+encodeURIComponent(id));
                if(!history || typeof history!=="object" || Array.isArray(history))throw new Error("Unrecognized /history response");
            }catch(error){missingSince.delete(id);continue;}
            // A WebSocket event may have settled this ID while awaiting HTTP.
            if(closed)return;
            if(terminal.has(id)){missingSince.delete(id);continue;}
            const record=history[id], outcome=directorHistoryOutcome(record);
            if(outcome){terminal.set(id,outcome);missingSince.delete(id);notify();continue;}
            // Allow time for the queue-to-history transition, and require two
            // successful observations separated by a full polling interval.
            const now=Date.now();
            if(!missingSince.has(id)){missingSince.set(id,now);continue;}
            if(now-missingSince.get(id)<DIRECTOR_JOB_POLL_MS)continue;
            terminal.set(id,record?"execution_unknown":"execution_removed");
            missingSince.delete(id);notify();
        }
    }
    function check(){
        if(closed)return Promise.resolve();
        if(!inFlight)inFlight=reconcile().catch(error=>{
            missingSince.clear();
            if(!closed)console.warn("[OBVPM Director] Job reconciliation failed",error);
        }).finally(()=>{inFlight=null;});
        return inFlight;
    }
    async function tick(){
        await check();
        if(!closed)timer=setTimeout(tick,DIRECTOR_JOB_POLL_MS);
    }
    timer=setTimeout(tick,0);
    return {check,close(){closed=true;clearTimeout(timer);missingSince.clear();}};
}

// Director v050 correlated materialization fallback.
// Derive execution IDs from the exact node objects, including subgraph paths.
function directorExecutionId(root, wanted) {
    const found=[], ancestors=new Set();
    function walk(graph, prefix) {
        if(!graph || ancestors.has(graph)) return;
        ancestors.add(graph);
        for(const node of graphNodes(graph)) {
            const id=prefix+String(node.id);
            if(node===wanted) found.push(id);
            if(node.subgraph) walk(node.subgraph,id+":");
        }
        ancestors.delete(graph);
    }
    walk(root,"");
    return found.length===1 ? found[0] : null;
}
const DIRECT_SNAPSHOT_FIELDS=["snapshot_raw_analysis","snapshot_director_context","materialized"];
const DIRECT_SHOT_FIELDS=["shot_direction","shot_h3_prompt","shot_analysis","shot_gen2_thinking","shot_gen2_raw_json","shot_validation","materialized"];
function directorCapturePayload(raw,fields) {
    try {
        const v=Array.isArray(raw)?raw[0]:raw;
        const s=typeof v==="string"?JSON.parse(v):v;
        if(!s || typeof s!=="object" || s.materialized!==true ||
            !fields.every(k=>k==="materialized" || typeof s[k]==="string")) return null;
        return s;
    } catch(_) {return null;}
}
function directorFieldValues(node,fields) {
    return fields.map(k=>widgetOf(node,k)?.value);
}
function directorFieldsMatch(node,state,fields) {
    return fields.every(k=>widgetOf(node,k) && widgetOf(node,k).value===state[k]);
}
function directorFieldsUnchanged(node,fields,initial) {
    return fields.every((k,i)=>widgetOf(node,k) && widgetOf(node,k).value===initial[i]);
}
function directorApplySnapshotCapture(node,state) {
    applyWidgetValues(node,state,DIRECT_SNAPSHOT_FIELDS);
    noteCoreSnapshotCapture(node);
    console.log("[OBVPM Director] Pass #1 analysis and context materialized.");
}
function directorApplyShotCapture(node,state) {
    node.properties=node.properties||{};
    if(state?.schema) node.properties.director_state_schema=state.schema;
    if(state?.schema_version!==undefined) node.properties.director_state_schema_version=state.schema_version;
    const wasFrozen=isFrozen(node);
    applyWidgetValues(node,state,DIRECT_SHOT_FIELDS);
    applyShotStateWidgetLayout(node);
    node.__directorValidatedPrompt=state.shot_h3_prompt;
    node.__directorValidationFresh=true;
    node.__directorCaptureRevision=(node.__directorCaptureRevision??0)+1;
    noteCoreShotCapture(node);
    syncApplyButton(node);
    handleFreshApproval(node,state,wasFrozen);
    console.log("[OBVPM Director] Shot State materialized; Composer branch is now lazy-blocked.");
}
function directorReconcileCaptures(tx, info, shot, snapshotState) {
    const {editor,graph,snapshot}=tx;
    if(!topLevelEditor(editor,graph) ||
        directorExecutionId(graph,editor)!==info.editorId ||
        directorExecutionId(graph,snapshot)!==info.snapshotId ||
        !directorReachable(editor,true).includes(snapshot) ||
        autoApproveEnabled(editor)!==info.approve ||
        (tx.signature&&!contextStillMatches(tx)))
        throw new Error("Director capture refused: graph or controls changed");
    if(!shot?.shot_h3_prompt?.trim()) throw new Error("Director capture refused: empty Shot State");
    let restoreSnapshot=false, restoreShot=false;
    if(info.snapshotFrozen) {
        if(!isFrozen(snapshot)||!snapshotComplete(snapshot)||
            !directorFieldsUnchanged(snapshot,DIRECT_SNAPSHOT_FIELDS,info.snapshotBefore))
            throw new Error("Director capture refused: frozen Snapshot changed");
    } else {
        if(!snapshotState?.snapshot_raw_analysis?.trim() || !snapshotState?.snapshot_director_context?.trim())
            throw new Error("Director capture refused: no complete correlated Snapshot payload");
        if(isFrozen(snapshot)) {
            if(!directorFieldsMatch(snapshot,snapshotState,DIRECT_SNAPSHOT_FIELDS))
                throw new Error("Director capture refused: Snapshot differs from this job");
        } else {
            if(!directorFieldsUnchanged(snapshot,DIRECT_SNAPSHOT_FIELDS,info.snapshotBefore))
                throw new Error("Director capture refused: Snapshot widgets changed");
            restoreSnapshot=true;
        }
    }
    if(isFrozen(editor)) {
        if(!directorFieldsMatch(editor,shot,DIRECT_SHOT_FIELDS))
            throw new Error("Director capture refused: Shot State differs from this job");
    } else {
        if(!directorFieldsUnchanged(editor,DIRECT_SHOT_FIELDS,info.shotBefore))
            throw new Error("Director capture refused: Shot State widgets changed");
        restoreShot=true;
    }
    // Validate both states before committing either. Never synthesize a gate.
    if(restoreSnapshot) directorApplySnapshotCapture(snapshot,snapshotState);
    if(restoreShot) directorApplyShotCapture(editor,shot);
    if(restoreSnapshot||restoreShot) console.info("[OBVPM Director] DIRECT correlated capture fallback",{
        snapshot:restoreSnapshot, shot:restoreShot, snapshotId:info.snapshotId, editorId:info.editorId
    });
    if(!isFrozen(snapshot)||!isFrozen(editor)) throw new Error("Director capture fallback did not materialize both gates");
}

async function runTargetedDirector(tx) {
    const {editor}=tx;
    const info={editorId:directorExecutionId(tx.graph,editor),
        snapshotId:directorExecutionId(tx.graph,tx.snapshot),
        snapshotFrozen:isFrozen(tx.snapshot), approve:autoApproveEnabled(editor),
        snapshotBefore:directorFieldValues(tx.snapshot,DIRECT_SNAPSHOT_FIELDS),
        shotBefore:directorFieldValues(editor,DIRECT_SHOT_FIELDS)};
    if(info.editorId!==String(editor.id)||!info.snapshotId)
        throw new Error("Director capture refused: ambiguous execution IDs");
    // Capture the real prompt_id at the v1.59.6 API boundary. Do not infer it
    // from a generic 'executed' event or a queue count. Reject any attempt to
    // submit phase A without its single Shot Editor partial-execution target.
    if (typeof api.queuePrompt!=="function" || typeof api.addEventListener!=="function" ||
        typeof api.removeEventListener!=="function") throw new Error("Targeted queue API unavailable");
    // Director 019 Phase A raw queue adapter: the Timeline supplies context,
    // but this is not a timeline generation / hunt / regenerate request.
    // The verified 0.7.0 queue module exposes its single-job transport.
    let rawQueue=null, targetData=null;
    if(tx.mode==="obvpm") {
        rawQueue=await directorTimelineRawQueue();
        if(rawQueue) targetData=await app.graphToPrompt(tx.graph,{obvpmTargets:[String(editor.id)]});
        if(!await queueIsIdle()) throw new Error("Queue changed before Director-only submission");
        if(!topLevelEditor(editor,tx.graph)||isFrozen(editor)||
            (tx.signature&&!contextStillMatches(tx)))
            throw new Error("Graph or controls changed before Director-only submission");
        console.debug("[OBVPM Director] 019 Phase A: single targeted job",String(editor.id));
    }
    const original=api.queuePrompt;
    const captures=new Map(), terminal=new Map(), analysisCaptured=new Set();
    const snapshotCaptures=new Map();
    let promptId=null, submitted=false, doneResolve;
    const done=new Promise(resolve=>{doneResolve=resolve;});
    const notify=()=>{if(promptId && terminal.has(promptId)) doneResolve(terminal.get(promptId));};
    const onCapture=e=>{
        const d=e.detail;
        if (!d?.prompt_id || (promptId && String(d.prompt_id)!==promptId)) return;
        if(String(d.node)===info.snapshotId && d.output?.director_analysis_snapshot) {
            const snapshotState=directorCapturePayload(d.output.director_analysis_snapshot,DIRECT_SNAPSHOT_FIELDS);
            if(snapshotState) {
                snapshotCaptures.set(String(d.prompt_id),snapshotState);
                analysisCaptured.add(String(d.prompt_id));
                if(promptId===String(d.prompt_id))oneRunStatus(editor,"Running · Pass #2");
            }
        }
        if(String(d.node)===info.editorId) {
            const state=directorCapturePayload(d.output?.director_shot_state,DIRECT_SHOT_FIELDS);
            if(state) captures.set(String(d.prompt_id),state);
        }
    };
    const onTerminal=e=>{
        const d=e.detail;
        if (!d?.prompt_id || (promptId && String(d.prompt_id)!==promptId)) return;
        if(!terminal.has(String(d.prompt_id)))terminal.set(String(d.prompt_id),e.type);notify();
    };
    const terminalTypes=["execution_success","execution_error","execution_interrupted"];
    api.addEventListener("executed",onCapture);
    for(const t of terminalTypes) api.addEventListener(t,onTerminal);
    let timeout, monitor;
    const guard=async function(number,data,options) {
        const ids=options?.partialExecutionTargets;
        const target=data?.output?.[String(editor.id)];
        if (submitted || !Array.isArray(ids) || ids.length!==1 || String(ids[0])!==String(editor.id) ||
            target?.class_type!=="H3DirectorShotState" || target?.inputs?.materialized!==false) {
            console.warn("[OBVPM Director] Phase A guard refused",{
                route:rawQueue?"timeline-raw":"app", submitted,
                expectedTarget:String(editor.id),
                actualTargets:Array.isArray(ids)?ids.map(String):null,
                targetClass:target?.class_type??null,
                materialized:target?.inputs?.materialized??null
            });
            throw new Error("Director phase refused a non-targeted, duplicate or frozen submission");
        }
        submitted=true;
        const r=await original.apply(this,arguments);
        if(!r?.prompt_id) throw new Error("Targeted job returned no prompt_id");
        promptId=String(r.prompt_id);if(analysisCaptured.has(promptId))oneRunStatus(editor,"Running · Pass #2");notify();return r;
    };
    try {
        api.queuePrompt=guard;
        let queued;
        try {
            // No app.queuePrompt Timeline/Hunt interception for phase A.
            // Raw uses the current api.queuePrompt, so the existing guard
            // and other API wrappers still see exactly one targeted job.
            if(rawQueue) queued=await rawQueue(0,targetData,{partialExecutionTargets:[String(editor.id)]});
            else queued=await app.queuePrompt(0,1,{queueNodeIds:[String(editor.id)]});
        }
        finally {if(api.queuePrompt===guard)api.queuePrompt=original;}
        if(queued===false || !submitted || !promptId) throw new Error("Director-only queue was not confirmed");
        monitor=monitorDirectorJobs(new Set([promptId]),terminal,notify);
        const result=await Promise.race([done,new Promise(resolve=>{timeout=setTimeout(()=>resolve("timeout"),30*60*1000);})]);
        if(result!=="execution_success") {
            const reason=result==="execution_removed"?"removed from Queue":result==="execution_unknown"?"outcome unknown":result;
            throw new Error(`Director job ended: ${reason}; no generation queued`);
        }
        const state=captures.get(promptId);
        if(!state) throw new Error("No fresh Shot Editor capture for this Director job");
        if(!isFrozen(tx.snapshot)||!isFrozen(editor))
            directorReconcileCaptures(tx,info,state,snapshotCaptures.get(promptId));
        return state;
    } finally {
        if(api.queuePrompt===guard)api.queuePrompt=original;
        clearTimeout(timeout);
        monitor?.close();
        api.removeEventListener("executed",onCapture);
        for(const t of terminalTypes)api.removeEventListener(t,onTerminal);
    }
}

async function queueNativeHunt(tx, expectedPrompt) {
    const original=api.queuePrompt,editor=tx.editor;
    const nativeLabel=tx.mode==="vanilla"?"H3":"OBVPM Hunt";
    if(typeof original!=="function"||typeof api.addEventListener!=="function") throw new Error("Native submission API unavailable");
    const ids=new Set(), started=new Set(), terminal=new Map(), types=["execution_success","execution_error","execution_interrupted"];
    let submissionFinished=false, submissionFailed=false, monitor, closed=false;
    const token={check:()=>monitor?.check()}; editor.__directorNativeRun=token;
    function cleanup(){
        if(closed)return;closed=true;monitor?.close();
        for(const t of types)api.removeEventListener(t,onTerminal);
        api.removeEventListener("execution_start",onStart);
        if(editor.__directorNativeRun===token)delete editor.__directorNativeRun;
    }
    function settle(){
        if(closed||!submissionFinished||!ids.size||![...ids].every(id=>terminal.has(id)))return;
        const outcomes=[...ids].map(id=>terminal.get(id));
        cleanup();
        const result=submissionFailed?"Stopped · Native submission incomplete; inspect results":
            outcomes.includes("execution_removed")?"Stopped · Native job(s) removed from Queue":
            outcomes.includes("execution_unknown")?"Stopped · Native job outcome unknown; inspect results":
            outcomes.every(t=>t==="execution_success")?"Done · Native job(s) completed":"Stopped · Native job failed/interrupted";
        oneRunStatus(editor,result);
    }
    function onTerminal(e){
        const id=e.detail?.prompt_id;
        if(id!=null && (!submissionFinished||ids.has(String(id))) && !terminal.has(String(id)))terminal.set(String(id),e.type);
        settle();
    }
    function onStart(e){
        const id=e.detail?.prompt_id;
        if(closed||id==null||terminal.has(String(id))|| (submissionFinished&&!ids.has(String(id))))return;
        started.add(String(id));
        if(submissionFinished&&ids.has(String(id)))oneRunStatus(editor,"Generating · "+nativeLabel);
    }
    for(const t of types)api.addEventListener(t,onTerminal);
    api.addEventListener("execution_start",onStart);
    const guard=async function(number,data,options){
        const output=data?.output,recipe=output?.[String(tx.recipe.id)];
        if(tx.mode==="vanilla"&&(timelineMode(tx.graph).mode!=="vanilla"||generationSignature(tx.graph,null)!==tx.signature))
            throw new Error("Native generation refused: Vanilla graph changed");
        if(!topLevelEditor(editor,tx.graph)||recipe?.class_type!=="H3DirectorRecipePrompt"||recipe?.inputs?.prompt_text!==expectedPrompt||
            (Array.isArray(options?.partialExecutionTargets)&&options.partialExecutionTargets.length))
            throw new Error("Native generation refused: wrong Recipe literal or partial target");
        const editorNode=output?.[String(editor.id)];
        if(editorNode?.class_type!=="H3DirectorShotState"||editorNode.inputs?.materialized!==true)
            throw new Error("Native generation refused: Shot Editor gate open or missing");
        const snapshots=Object.values(output??{}).filter(n=>n?.class_type==="H3DirectorAnalysisSnapshot");
        for(const node of Object.values(output??{})) {
            if(node?.class_type==="H3DirectorShotState"&&node.inputs?.materialized!==true)
                throw new Error("Native generation refused: a Shot Editor gate was serialized open");
            // Snapshot is not an output node. A frozen Shot Editor does not
            // request its lazy inputs, so its unique upstream snapshot may
            // remain open for the next deliberate re-analysis.
            if(node?.class_type==="H3DirectorAnalysisSnapshot"&&node.inputs?.materialized!==true&&
                !(tx.allowOpenSnapshot&&snapshots.length===1))
                throw new Error("Native generation refused: unexpected open Analysis Snapshot");
        }
        const r=await original.apply(this,arguments);
        if(r?.prompt_id)ids.add(String(r.prompt_id));
        return r;
    };
    try{
        api.queuePrompt=guard;
        const ok=await app.queuePrompt(0,1);
        if(ok===false||!ids.size)throw new Error("Native generation queue not confirmed; inspect Queue before retrying");
        submissionFinished=true;
        oneRunStatus(editor,([...ids].some(id=>started.has(id))?"Generating · ":"Queued · ")+nativeLabel);
        // Native events can arrive before queuePrompt returns; settle after
        // collecting all IDs accepted during this native submission.
        settle();
        if(!closed)monitor=monitorDirectorJobs(ids,terminal,settle);
    }catch(error){
        // A multi-job submission can fail after accepting some prompt IDs.
        // Continue watching those jobs; do not unlock an active partial hunt.
        if(ids.size&&!closed){
            submissionFailed=true;submissionFinished=true;settle();
            if(!closed&&!monitor)monitor=monitorDirectorJobs(ids,terminal,settle);
        }else cleanup();
        throw error;
    }
    finally{if(api.queuePrompt===guard)api.queuePrompt=original;}
}

async function runDirectorAndHunt(editor) {
    if(directorOneRun||editor.__directorQueuePending){
        oneRunStatus(editor,"Running · DIRECT transaction already active");return false;
    }
    if(editor.__directorNativeRun){
        oneRunStatus(editor,"Generating · Native job(s) still tracked; checking Queue");
        // An explicit click accelerates reconciliation but never auto-submits
        // a second job. Once released, the next intentional click can run.
        void editor.__directorNativeRun.check?.();return false;
    }
    const graph=app.graph,approve=autoApproveEnabled(editor),originallyFrozen=isFrozen(editor);
    if(originallyFrozen&&!approve){oneRunStatus(editor,"Ready · Frozen · no execution");return true;}
    const recipe=uniqueRecipe(graph),{mode,timeline}=timelineMode(graph);
    const snapshots=directorReachable(editor,true).filter(isAnalysisSnapshotNode);
    if(!topLevelEditor(editor,graph)||snapshots.length!==1||typeof app.queuePrompt!=="function"){
        oneRunStatus(editor,"Stopped · check top-level Editor, Analysis Snapshot and Queue API");return false;
    }
    if(approve&&!recipe){oneRunStatus(editor,"Stopped · Auto-Approve requires one top-level Recipe Prompt");return false;}
    if(approve&&mode==="ambiguous"){oneRunStatus(editor,"Stopped · multiple or nested OBVPM Timelines");return false;}
    const snapshot=snapshots[0];
    const tx={editor,graph,snapshot,recipe,timeline,mode,allowOpenSnapshot:originallyFrozen&&!isFrozen(snapshot),
        signature:approve?generationSignature(graph,timeline):null,recipeBefore:widgetOf(recipe,"prompt_text")?.value};
    directorOneRun=tx;editor.__directorQueuePending=true;
    let startedDirector=false,committed=false;
    try{
        if(!await queueIsIdle())throw new Error("Queue is not idle; finish the existing job first");
        if(!topLevelEditor(editor,graph)||autoApproveEnabled(editor)!==approve||isFrozen(editor)!==originallyFrozen||
            (approve&&!contextStillMatches(tx)))throw new Error("Graph or controls changed before queueing");
        if(originallyFrozen){
            // Pass #2 is the authoritative freeze barrier, even with Pass #1 open.
            if(!String(tx.recipeBefore??"").trim())throw new Error("Frozen Editor but empty Recipe; apply a prompt first");
            oneRunStatus(editor,"Frozen · native generation with existing Recipe");
        }else{
            if(isFrozen(snapshot)&&!snapshotComplete(snapshot))throw new Error("Frozen Analysis Snapshot incomplete; turn Pass #1 OFF");
            startedDirector=true;
            oneRunStatus(editor,isFrozen(snapshot)?"Running · Pass #2":"Running · Pass #1 + #2");
            const state=await runTargetedDirector(tx);
            if(!topLevelEditor(editor,graph)||!isFrozen(editor)||!isFrozen(snapshot))throw new Error("Director gates did not materialize");
            if(!approve){
                // Explicit manual DIRECT: retain the editor result without applying
                // to the Recipe, even if a legacy empty NEXT reservation is armed.
                committed=true;
                const outcome=validationOutcome(state.shot_validation).state;
                oneRunStatus(editor,outcome==="FAIL"||outcome==="UNKNOWN"?"Stopped · Validation failed/unknown":"Done · Review / manual Apply");
                return true;
            }
            if(!canAutoApprove(state))throw new Error("Fresh prompt failed validation or validation is missing");
            if(!contextStillMatches(tx))throw new Error(mode==="vanilla"?"Vanilla graph or Recipe changed during Director run":"Timeline, hunt settings or Recipe changed during Director run");
            if(!await waitForIdle())throw new Error("Queue changed before generation; no automatic continuation");
            if(!contextStillMatches(tx))throw new Error(mode==="vanilla"?"Vanilla graph or Recipe changed before approval":"Timeline or Recipe changed before approval");
            if(!writeApproved(editor,state,recipe,timeline))throw new Error("Auto-Approve could not commit the fresh prompt");
            committed=true;
        }
        if(!topLevelEditor(editor,graph)||!isFrozen(editor)||(!tx.allowOpenSnapshot&&!isFrozen(snapshot))||!autoApproveEnabled(editor))
            throw new Error("Director/graph state changed; no generation queued");
        await queueNativeHunt(tx,widgetOf(recipe,"prompt_text").value);
        return true;
    }catch(error){
        if(startedDirector&&!committed&&topLevelEditor(editor,graph))setMaterialized(editor,false);
        oneRunStatus(editor,`Stopped · ${error?.message??error}`);
        console.warn("[OBVPM Director] DIRECT stopped",error);return false;
    }finally{editor.__directorQueuePending=false;directorOneRun=null;editor.__directorPlanKey=planKey(editor);}
}


// Persist the native Snapshot's three named widgets, including when nested.
// Do not introduce a separate project cache or reconstruct raw context from a
// normalized Shot Editor. The workflow remains the sole persistence source.
const SNAPSHOT_KEYS = ["materialized", "snapshot_raw_analysis", "snapshot_director_context"];
function snapshotWidgetValues(node) {
    const result = {};
    for (const key of SNAPSHOT_KEYS) {
        const w = node?.widgets?.find(v => v.name === key);
        if (w) result[key] = w.value;
    }
    return result;
}
function writeSnapshotSerialization(node, data) {
    if (!data || typeof data !== "object") return;
    const values = snapshotWidgetValues(node);
    if (!SNAPSHOT_KEYS.every(k => Object.prototype.hasOwnProperty.call(values,k))) return;
    data.widgets_values_named = {...(data.widgets_values_named ?? {}), ...values};
    // The three backend widgets are in fixed order; leave unrelated widgets intact.
    const old = Array.isArray(data.widgets_values) ? [...data.widgets_values] : [];
    for (let i=0;i<SNAPSHOT_KEYS.length;i++) old[i]=values[SNAPSHOT_KEYS[i]];
    data.widgets_values=old;
}
function snapshotComplete(node) {
    const v = snapshotWidgetValues(node);
    return typeof v.snapshot_raw_analysis === "string" && !!v.snapshot_raw_analysis.trim() &&
        typeof v.snapshot_director_context === "string" && !!v.snapshot_director_context.trim();
}
function restoreSnapshotSerialization(node, data) {
    const named=data?.widgets_values_named;
    if (!named || !SNAPSHOT_KEYS.every(k => Object.prototype.hasOwnProperty.call(named,k))) return;
    // Explicit saved blanks are authoritative; never resurrect previous data.
    if (typeof named.materialized !== "boolean" || typeof named.snapshot_raw_analysis !== "string" ||
        typeof named.snapshot_director_context !== "string") return;
    for (const key of SNAPSHOT_KEYS) {
        const w = node.widgets?.find(v=>v.name===key);
        if (w) w.value=named[key];
    }
}
function applyWidgetValues(node, state, keys) {
    for (const key of keys) {
        const w = node.widgets?.find(x => x.name === key);
        if (w && Object.prototype.hasOwnProperty.call(state, key)) {
            w.value = state[key] ?? "";
            if (w.callback) w.callback(w.value, app.canvas, node, w);
        }
    }
    if (isAnalysisSnapshotNode(node)) {
        writeSnapshotSerialization(node,node);
        node.graph?.change?.();
        if (node.graph !== app.graph) app.graph?.change?.();
    }
    node.setDirtyCanvas(true, true);
    app.graph?.setDirtyCanvas?.(true, true);
}

// Hide presentation only. The underlying widget objects, names, values and
// serialisation order remain intact for frozen state and old workflow restore.
function hideDirectorWidget(w) {
    if (!w) return;
    w.options = w.options || {};
    w.options.getHeight = () => 0;
    w.options.getMinHeight = () => 0;
    w.options.getMaxHeight = () => 0;
    w.computeSize = () => [0, -4];
    w.draw = () => {};
    try { w.hidden = true; } catch (_) {}
    if (w.element?.style) w.element.style.display = "none";
}
function applyShotStateWidgetLayout(node) {
    for (const name of ["shot_direction", "shot_analysis", "shot_gen2_thinking", "shot_gen2_raw_json", "shot_validation",
        "View saved Gen #2 Thinking", "View saved Gen #2 Raw JSON", "View / Copy Director Debug Report"]) {
        hideDirectorWidget(node.widgets?.find(w => w.name === name));
    }
    const w = node.widgets?.find(w => w.name === "shot_h3_prompt");
    if (w) {
        w.options = w.options || {};
        w.options.getHeight = () => "100%";
        w.options.getMinHeight = () => 100;
        if (w.element?.style) {
            w.element.style.setProperty("--comfy-widget-height", "100%");
            w.element.style.setProperty("--comfy-widget-min-height", "100px");
        }
    }
    requestAnimationFrame(() => {
        node.onResize?.(node.size);
        node.setDirtyCanvas?.(true, true);
    });
}

// H3-DIRECTOR-GEN2-TRACE-DEV5
// View persisted diagnostic widgets locally. No queue, fetch or LLM evaluation.
function viewSavedGen2Trace(node, key, title, providedContent = null) {
    const content = typeof providedContent === "string"
        ? providedContent : node.widgets?.find(w => w.name === key)?.value;
    if (typeof content !== "string" || !content.trim()) {
        recipeNotice(`${title} is empty. Connect Generate #2's matching output to the ` +
            "Shot Editor's optional input and run DIRECT once to capture it.");
        return;
    }
    const overlay = document.createElement("div");
    overlay.style.cssText = "position:fixed;inset:0;background:rgba(0,0,0,.7);" +
        "z-index:2147483640;display:flex;align-items:center;justify-content:center;padding:3vh 3vw;";
    const panel = document.createElement("div");
    panel.style.cssText = "display:flex;flex-direction:column;gap:12px;width:min(1150px,96vw);" +
        "height:min(850px,92vh);padding:18px;border-radius:12px;background:var(--comfy-menu-bg,#242424);" +
        "color:var(--input-text,#eee);box-shadow:0 10px 35px #0009;box-sizing:border-box;";
    const header = document.createElement("div");
    header.style.cssText = "display:flex;gap:8px;align-items:center;justify-content:space-between;";
    const heading = document.createElement("strong");
    heading.textContent = `${title} · ${isCore(node) ? "Director Core" : isAnalysisSnapshotNode(node) ? "Analysis Snapshot" : node.type === "H3DirectorStatus" ? "Director Status" : "Shot Editor"} #${node.id}`;
    const controls = document.createElement("div");
    controls.style.cssText = "display:flex;gap:8px;";
    const copy = document.createElement("button");
    copy.textContent = "Copy";
    const close = document.createElement("button");
    if(typeof directorUI!=="undefined"){directorUI.styleButton(copy);directorUI.styleButton(close);}
    close.textContent = "Close";
    for (const button of [copy, close]) button.style.cssText = "padding:6px 12px;cursor:pointer;";
    const text = document.createElement("textarea");
    text.readOnly = true;
    text.spellcheck = false;
    text.value = content;
    text.style.cssText = "flex:1;min-height:0;width:100%;box-sizing:border-box;resize:none;" +
        "padding:12px;border-radius:6px;background:var(--comfy-input-bg,#151515);" +
        "color:var(--input-text,#eee);font:13px/1.5 ui-monospace,monospace;" +
"white-space:pre-wrap;overflow-wrap:anywhere;";
    const dismiss = () => { document.removeEventListener("keydown", onKeyDown); overlay.remove(); };
    const onKeyDown = event => { if (event.key === "Escape") dismiss(); };
    close.addEventListener("click", dismiss);
    overlay.addEventListener("click", event => { if (event.target === overlay) dismiss(); });
    copy.addEventListener("click", async () => {
        try {
            if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(content);
            else { text.select(); document.execCommand("copy"); }
            copy.textContent = "Copied";
        } catch (error) { console.warn("[OBVPM Director] trace copy failed", error); text.select(); }
    });
    controls.append(copy, close);
    header.append(heading, controls);
    panel.append(header, text);
    overlay.append(panel);
    document.body.append(overlay);
    document.addEventListener("keydown", onKeyDown);
    close.focus();
}

// H3-DIRECTOR-DEBUG-REPORT-DEV6
// Single read-only snapshot of three existing pipeline results. No queue, fetch,
// ComfyUI output linking or extra model execution occurs when viewing/copying.
function buildDirectorDebugReport(node) {
    const stored = key => {
        const value = node.widgets?.find(w => w.name === key)?.value;
        return typeof value === "string" && value.trim() ? value : "[NOT CAPTURED]";
    };
    const prettyJson = value => {
        if (value === "[NOT CAPTURED]") return value;
        try { return JSON.stringify(JSON.parse(value), null, 2); }
        catch (_) { return value; }
    };
    const materialized = node.widgets?.find(w => w.name === "materialized")?.value === true;
    return [
        `OBVPM DIRECTOR — SHOT DEBUG REPORT`,
        `Shot Editor #${node.id} | materialized=${materialized}`,
        `Local saved values only; opening this report does NOT execute either LLM.`,
        ``,
        `========== 1 / 3 — SHOT ANALYSIS JSON ==========`,
        prettyJson(stored("shot_analysis")),
        ``,
        `========== 2 / 3 — GENERATE #2 RAW JSON ==========`,
        prettyJson(stored("shot_gen2_raw_json")),
        ``,
        `========== 3 / 3 — RESPONSE VALIDATION ==========`,
        stored("shot_validation"),
    ].join("\n");
}

// Compact status line. It is UI-only, never part of the execution payload or
// serialized workflow. Accepted role bindings live in Director Context / Shot Analysis.
function attachReferenceStatus(node) {
    if (node.widgets?.some(w => w.name === "director_reference_status")) return;
    const w = node.addWidget("text", "director_reference_status",
        "○ Reference roles: awaiting analysis", null,
        { serialize: false, readOnly: true });
    if (w) {
        w.options = { ...(w.options || {}), serialize: false, readOnly: true };
        w.disabled = true;
    }
}

function updateReferenceStatus(node, summary) {
    const w = node?.widgets?.find(x => x.name === "director_reference_status");
    if (!w) return;
    w.value = String(summary || "○ Reference roles: awaiting analysis");
    node.setDirtyCanvas?.(true, true);
    app.graph?.setDirtyCanvas?.(true, true);
}

// Resolve boundaries by graph identity, not by numeric node ID. Subgraph
// interface pseudo-nodes -10/-20 connect to the corresponding host slots.
function graphNodes(graph) { return graph?._nodes ?? graph?.nodes ?? []; }
function allDirectorGraphNodes(root = app.graph) {
    const result = [], seen = new Set();
    function walk(graph, host = null) {
        if (!graph || seen.has(graph)) return;
        seen.add(graph);
        for (const node of graphNodes(graph)) {
            result.push({node, graph, host});
            if (node.subgraph) walk(node.subgraph, node);
        }
    }
    walk(root); return result;
}
function getGraphLink(graph, id) {
    if (id == null) return undefined;
    return graph?.getLink?.(id) ?? graph?.links?.get?.(id) ?? graph?.links?.[id];
}
function linkEnd(link, upstream) {
    return upstream ? [link?.origin_id ?? link?.[1], link?.origin_slot ?? link?.[2]]
        : [link?.target_id ?? link?.[3], link?.target_slot ?? link?.[4]];
}
function directorReachable(start, upstream) {
    const entries = allDirectorGraphNodes(), byNode = new Map(entries.map(e => [e.node,e]));
    const seen = new Set(), found = [], pending = [start];
    function follow(graph, id, depth = 0) {
        if (depth > 15 || id == null) return;
        const link = getGraphLink(graph,id);
        if (!link) return;
        const [nodeId,slot] = linkEnd(link,upstream);
        // Recent ComfyUI frontends normalize boundary node IDs to strings.
        if ((upstream && String(nodeId) === "-10") || (!upstream && String(nodeId) === "-20")) {
            for (const e of entries.filter(e => e.node.subgraph === graph)) {
                if (upstream) follow(e.graph,e.node.inputs?.[slot]?.link,depth+1);
                else for (const l of e.node.outputs?.[slot]?.links ?? []) follow(e.graph,l,depth+1);
            }
            return;
        }
        const node = graph?.getNodeById?.(nodeId) ?? graphNodes(graph).find(n => String(n.id) === String(nodeId));
        if (!node) return;
        if (node.subgraph) {
            const ports = upstream ? node.subgraph.outputs : node.subgraph.inputs;
            const port = ports?.[slot];
            for (const l of port?.linkIds ?? port?.links ?? []) follow(node.subgraph,l,depth+1);
        } else pending.push(node);
    }
    while (pending.length && seen.size < 1500) {
        const node = pending.shift(); if (!node || seen.has(node)) continue;
        seen.add(node); if (node !== start) found.push(node);
        const graph = byNode.get(node)?.graph ?? node.graph ?? app.graph;
        if (upstream) for (const i of node.inputs ?? []) follow(graph,i.link);
        else for (const o of node.outputs ?? []) for (const l of o.links ?? []) follow(graph,l);
    }
    return found;
}
function upstreamRequestBuilders(start) {
    return directorReachable(start,true).filter(n => (n.type === "H3DirectorRequestBuilder" || ((n.type === "H3DirectorContextRequestBuilder" || n.type === "H3DirectorContextRequestBuilderVanilla") || n.type === "H3DirectorContextRequestBuilderBundle")) || (n.comfyClass === "H3DirectorRequestBuilder" || ((n.comfyClass === "H3DirectorContextRequestBuilder" || n.comfyClass === "H3DirectorContextRequestBuilderVanilla") || n.comfyClass === "H3DirectorContextRequestBuilderBundle")));
}

function isAnalysisSnapshotNode(node) {
    return node?.comfyClass === "H3DirectorAnalysisSnapshot"
        || node?.type === "H3DirectorAnalysisSnapshot"
        || node?.constructor?.comfyClass === "H3DirectorAnalysisSnapshot";
}

function setMaterialized(node, value) {
    const w = node?.widgets?.find(x => x.name === "materialized");
    if (!w) return false;
    if (w.value === value) return false;
    w.value = value;
    if (!value && isShotStateNode(node)) node.__directorValidationFresh = false;
    w.callback?.(w.value, app.canvas, node, w);
    if (isShotStateNode(node)) syncApplyButton(node);
    if (isAnalysisSnapshotNode(node)) {
        writeSnapshotSerialization(node,node);
        node.graph?.change?.();
    }
    node.setDirtyCanvas?.(true, true);
    app.graph?.setDirtyCanvas?.(true, true);
    return true;
}

function downstreamEditors(start) { return directorReachable(start,false).filter(isShotStateNode); }

function colorButton(w, color) {
    if (!w) return;
    w.options = {...(w.options || {}), color, serialize: false};
    w.draw = function(ctx, node, width, y, height) {
        const h = Math.max(18, height || 20);
        ctx.save(); ctx.fillStyle = color; ctx.fillRect(12,y+1,Math.max(0,width-24),h-2);
        ctx.font = "12px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillStyle = "#fff";ctx.fillText(this.name,width/2,y+h/2);ctx.restore();
    };
}
// Appearance follows the same approval prerequisites as the existing action.
// An edited frozen prompt is deliberately still eligible for manual approval.
function syncApplyButton(editor) {
    const w = editor.widgets?.find(x => x.name === "Apply approved prompt to Recipe");
    if (!w) return;
    const ready = editor.widgets?.find(x => x.name === "materialized")?.value === true &&
        !!String(editor.widgets?.find(x => x.name === "shot_h3_prompt")?.value ?? "").trim() &&
        (app.graph?._nodes ?? []).some(n => isRecipePromptNode(n) && n.widgets?.some(v => v.name === "prompt_text"));
    if (editor.__directorApplyDOM && typeof directorUI !== "undefined") {
        if(editor.__directorApplyDOM.disabled === ready || editor.__directorApplyDOM.__directorReady !== ready) {
            directorUI.enable(editor.__directorApplyDOM,ready);editor.__directorApplyDOM.__directorReady=ready;
        }
        return;
    }
    if (!w.__directorApplyAppearance) w.__directorApplyAppearance = {draw: w.draw, color: w.options?.color, ready: false};
    const original = w.__directorApplyAppearance;
    w.disabled=!ready;
    if (original.ready === ready) return;
    original.ready = ready;
    if (ready) colorButton(w, "#2e7d4f");
    else {
        w.draw = original.draw;
        if (original.color === undefined) delete w.options.color;
        else w.options.color = original.color;
    }
    editor.setDirtyCanvas?.(true, true);
    app.graph?.setDirtyCanvas?.(true, true);
}

// dev15b: presentation only; never rename an executable input or alter a link.
function labelDirectorTimelineSocket(node) {
    if (node?.comfyClass !== "H3DirectorContextRequestBuilderBundle" && node?.type !== "H3DirectorContextRequestBuilderBundle") return;
    const slot = node.inputs?.find(i => i.name === "timeline_bundle");
    if (slot) { slot.label = "h3_timeline_outputs"; slot.localized_name = "h3_timeline_outputs"; }
}
function directorWidgetTip(widget, text) {
    if (!widget || !text) return;
    widget.tooltip = text;
    widget.options = {...(widget.options || {}), tooltip: text};
}
const DIRECTOR_ACTION_TIPS = {
    "▶ DIRECT": "Run the required Director passes according to both materialized gates. Auto-Approve may then start native generation.",
    "Apply approved prompt to Recipe": "Copy the reviewed H3 prompt to the literal Recipe Prompt node. Use native generation controls afterwards.",
    "Reset Director Context": "Clear saved Director analysis and shot state after confirmation; timeline clips are not deleted.",
    "Reset Director Context (clear saved state)": "Clear saved Director analysis and shot state after confirmation.",
    "Reset Director Context (this workflow)": "Clear saved Director state in this workflow after confirmation.",
    "View Pass #1 Direction": "Inspect the last captured analysis; a refresh-pending report may describe previous inputs.",
    "View Status": "Inspect the current Core wiring, materialization state and captured validation.",
    "View validation report": "Open the last captured validator report.",
    "View saved Gen #2 Thinking": "Inspect captured optional Generate #2 thinking without running inference.",
    "View saved Gen #2 Raw JSON": "Inspect captured optional Generate #2 raw output without running inference.",
    "View / Copy Director Debug Report": "Inspect or copy saved diagnostics; review private content before sharing."
};

// Retain the native widgets as the fallback; hide only after the DOM row exists.
function compactActions(node,name,actions,after=null,right=false) {
    if (typeof directorUI === "undefined" || typeof node.addDOMWidget !== "function" || typeof document === "undefined") return null;
    if (widgetOf(node,name)) return widgetOf(node,name);
    const buttons=actions.map(([native,label,kind,small])=>directorUI.button(label,()=>widgetOf(node,native)?.callback?.(),kind,DIRECTOR_ACTION_TIPS[native],small));
    const row=directorUI.toolbar(node,name,buttons,{right});
    if(!row)return null;
    for(const [native] of actions) hideDirectorWidget(widgetOf(node,native));
    if(after)putWidgetAfter(node,name,after);
    return {row,buttons};
}
function addActionButton(node, name, callback, color) {
    let w = node.widgets?.find(w => w.name === name);
    if (!w) w = node.addWidget("button", name, null, callback, { serialize: false });
    directorWidgetTip(w, DIRECTOR_ACTION_TIPS[name]);
    if (color) colorButton(w,color);
    return w;
}

// Keep DIRECT immediately underneath the materialized switch, instead of
// placing a queue control at the bottom of a long Shot Editor node. The
// button is UI-only: it never becomes a Python input or a saved widget value.
function putWidgetAfter(node, name, predecessor) {
    const widgets = node.widgets;
    if (!Array.isArray(widgets)) return;
    const from = widgets.findIndex(w => w.name === name);
    const before = widgets.findIndex(w => w.name === predecessor);
    if (from < 0 || before < 0 || from === before + 1) return;
    const [widget] = widgets.splice(from, 1);
    const at = widgets.findIndex(w => w.name === predecessor);
    widgets.splice(at + 1, 0, widget);
    node.setDirtyCanvas?.(true, true);
    app.graph?.setDirtyCanvas?.(true, true);
}

// Native ComfyUI supports explicitly-targeted output-node runs. The Shot
// Editor is OUTPUT_NODE=True in the backend, so asking for its ID makes
// ComfyUI evaluate its ancestors without scheduling unrelated H3 outputs.
// Fail closed: never fall back to app.queuePrompt(0, 1) (whole workflow).
async function executeDirectorOnly(editor) {
    syncDirectorCore();
    return runDirectorAndHunt(editor);
}

function isShotStateNode(node) {
    return node?.comfyClass === "H3DirectorShotState"
        || node?.type === "H3DirectorShotState"
        || node?.constructor?.comfyClass === "H3DirectorShotState";
}

// Explicit one-way handoff to a literal Recipe source. This does NOT connect
// Shot Editor to H3: OBVPM 0.5.2 resolves a single persistent text widget at
// queue time, and automatic clip Sync must never overwrite the Director desk.
function isRecipePromptNode(node) {
    return node?.comfyClass === "H3DirectorRecipePrompt"
        || node?.type === "H3DirectorRecipePrompt"
        || node?.constructor?.comfyClass === "H3DirectorRecipePrompt";
}

function recipeNotice(message) {
    if (typeof window !== "undefined" && typeof window.alert === "function") {
        window.alert(message);
    } else {
        console.warn(`[OBVPM Director] ${message}`);
    }
}

// Separate approval evidence travels with the existing native shot report.
// The Validator's original verdict remains intact. No approval is inferred
// from materialized or from the Recipe merely containing the same text.
const MANUAL_APPROVAL_RE = /\n\[Director manual approval v1: ([0-9]+:[0-9]+:[0-9]+)\]$/;
function originalValidation(value) { return String(value??"").replace(MANUAL_APPROVAL_RE, ""); }
const manualApprovalKeyCache = new WeakMap();
function manualApprovalKey(editor, report) {
    const values=[coreSnapshotProject(),widgetOf(editor,"shot_direction")?.value??"",
        widgetOf(editor,"shot_analysis")?.value??"",widgetOf(editor,"shot_h3_prompt")?.value??"",report];
    const cached=manualApprovalKeyCache.get(editor);
    if(cached&&values.every((v,i)=>v===cached.values[i]))return cached.key;
    const text=JSON.stringify(values);
    let a=2166136261,b=5381;
    for(let i=0;i<text.length;i++){a=Math.imul(a^text.charCodeAt(i),16777619);b=Math.imul(b,33)^text.charCodeAt(i);}
    const key=`${text.length}:${a>>>0}:${b>>>0}`;
    manualApprovalKeyCache.set(editor,{values,key});return key;
}
function manualApprovalMatches(editor) {
    const report=String(widgetOf(editor,"shot_validation")?.value??""), m=report.match(MANUAL_APPROVAL_RE);
    return !!m && m[1]===manualApprovalKey(editor,originalValidation(report));
}
function recordManualApproval(editor) {
    const w=widgetOf(editor,"shot_validation"); if(!w)return;
    const report=originalValidation(w.value);
    w.value=report+`\n[Director manual approval v1: ${manualApprovalKey(editor,report)}]`;
    w.callback?.(w.value,app.canvas,editor,w);
    editor.graph?.change?.(); app.graph?.change?.();
}
function applyApprovedPrompt(editor) {
    const materialized = editor.widgets?.find(w => w.name === "materialized")?.value === true;
    const prompt = editor.widgets?.find(w => w.name === "shot_h3_prompt")?.value;
    if (!materialized || typeof prompt !== "string" || !prompt.trim()) {
        recipeNotice("Freeze/materialize a non-empty Director Shot Editor prompt before applying it to a Recipe.");
        return false;
    }

    const candidates = (app.graph?._nodes ?? []).filter(isRecipePromptNode);
    if (!candidates.length) {
        recipeNotice("Add an H3 Director Recipe Prompt (obvpm) node first. Put it in its own [restore] group.");
        return false;
    }
    let target = candidates[0];
    if (candidates.length > 1) {
        // No implicit cross-shot overwrite when several Recipe nodes exist.
        const ids = candidates.map(n => String(n.id));
        if (typeof window?.prompt !== "function") {
            recipeNotice(`Multiple Recipe nodes (${ids.join(", ")}). Select one explicitly.`);
            return false;
        }
        const selected = window.prompt(
            `Multiple Recipe Prompt nodes exist. Enter the destination node ID: ${ids.join(", ")}`,
            ""
        );
        if (selected == null) return false;
        target = candidates.find(n => String(n.id) === selected.trim());
        if (!target) {
            recipeNotice("Invalid Recipe node ID; nothing was changed.");
            return false;
        }
    }
    const widget = target.widgets?.find(w => w.name === "prompt_text");
    if (!widget) {
        recipeNotice("Recipe node has no prompt_text widget; nothing was changed.");
        return false;
    }
    if (widget.value === prompt) { recordManualApproval(editor); return true; }
    if (typeof widget.value === "string" && widget.value.trim()) {
        // The Recipe prompt might be the historical take currently selected
        // by OBVPM Sync. Overwriting it MUST be a deliberate act.
        if (typeof window?.confirm !== "function" || !window.confirm(
            `Replace the existing Recipe Prompt on node #${target.id}?\n\n` +
            "This may currently be the prompt of a selected historical clip. " +
            "The Director workspace itself will not be changed."
        )) return false;
    }
    widget.value = prompt; // byte-for-byte text, including manual edits
    widget.callback?.(widget.value, app.canvas, target, widget);
    const nextTimeline = (app.graph?._nodes ?? []).find(n => timelineReservationState(n)?.selected);
    if (nextTimeline) markPreparedRecipe(target, nextTimeline, timelineReservationState(nextTimeline).key);
    target.setDirtyCanvas?.(true, true);
    app.graph?.change?.();
    app.graph?.setDirtyCanvas?.(true, true);
    if(widget.value!==prompt)return false;
    recordManualApproval(editor);
    console.log(`[OBVPM Director] applied ${prompt.length} chars to Recipe node #${target.id}. ` +
        "Use its prompt output directly for H3. Director workspace unchanged.");
    return true;
}

// rc25b: a Recipe belongs to a selected NEXT RUN, never implicitly to the
// historical clip highlighted immediately before it. OBVPM 0.5.2 owns the
// actual next_draft and [restore] syncing; this observer only clears an
// unmistakably NEW reservation and commits newly composed text to an empty
// reservation. It does not touch OBVPM's private frontend handlers.
const reservationSeen = new WeakMap();
const reservationPending = new WeakMap();
const reservationArmed = new WeakMap();
// Separate from pin handling: only a newly appended ROOT take may advance
// the implicit NEXT RUN. Never interpret an empty/cleared pin as that event.
const rootTrackSeen = new WeakMap();
const rootPending = new WeakMap();

function isDirectorGenerationPin(pin) {
    if (!pin || !["extend", "prepend", "bridge"].includes(pin.role) || !pin.source) {
        return false;
    }
    return pin.role !== "bridge" || !!pin.source2;
}

// OBSERVE only. The 016 timeline keeps an edited track in the UI and a
// separately persisted run track in next.track. A native Run promotes the
// edited track's parked reservation (nexts) to next. Do not write either.
function timelineTrackContext(node, doc) {
    const videos = (Array.isArray(doc.tracks) ? doc.tracks : []).filter(t =>
        t?.kind === "video" && typeof t.id === "string" && t.id);
    const first = videos[0];
    if (!first) return null;
    const run = videos.find(t => t.id === doc.next?.track) ?? first;
    const want = node.properties?.obvpm_tl_tracks?.active;
    const edited = videos.find(t => t.id === want) ?? first;
    const body = next => {
        if (!next || typeof next !== "object" || Array.isArray(next)) return null;
        const {track, ...rest} = next;
        return Object.keys(rest).length ? rest : null;
    };
    const pin = (edited.id === run.id ? body(doc.next) : null)
        ?? body(doc.nexts?.[edited.id]);
    return {videos, edited, pin};
}
function realVideoPaths(track) {
    return (Array.isArray(track?.clips) ? track.clips : []).flatMap(c =>
        typeof c?.path === "string" && c.path.trim() ? [c.path.trim()] : []);
}
function timelineReservationState(node) {
    if (!isTimelineNode(node)) return null;
    const raw = node.widgets?.find(w => w.name === "sequence")?.value;
    if (typeof raw !== "string" || !raw.trim().startsWith("{")) return null;
    try {
        const doc = JSON.parse(raw);
        if (doc?.obvpm_timeline !== 1) return null;
        const tracks = timelineTrackContext(node, doc);
        if (!tracks) return null;
        const {videos, edited, pin} = tracks;
        const projectKey = doc.project?.id
            ? JSON.stringify([doc.project.id, doc.project.timeline ?? null]) : null;
        const videoPaths = realVideoPaths(edited);
        const identity = {
            track: edited.id,
            project: projectKey,
            role: pin?.role ?? "root",
            source: pin?.source ?? null,
            source2: pin?.source2 ?? null,
        };
        const activePin = isDirectorGenerationPin(pin);
        if (!activePin) {
            identity.root_after = videoPaths.at(-1) ?? null;
            identity.root_clip_count = videoPaths.length;
        }
        return {
            selected: node.properties?.obvpm_tl_next_sel === true,
            key: JSON.stringify(canonical(identity)),
            trackId: edited.id,
            videoPaths,
            allVideoPaths: videos.flatMap(realVideoPaths),
            projectKey,
            activePin,
            // A plan may temporarily be injected on a different run track.
            queueInjected: !!(doc.next?.plan || pin?.plan || doc.plan),
            // Settings are deliberately workflow-wide, not per-track in 016.
            draft: doc.next_draft ?? null,
        };
    } catch (_) { return null; }
}
function sameTimelineContext(a, b) {
    return !!a && !!b && a.trackId === b.trackId && a.projectKey === b.projectKey;
}
function cancelTimelineTimer(pending, timeline) {
    const timer = pending.get(timeline);
    if (timer != null) clearTimeout(timer);
    pending.delete(timeline);
}
function stillLiveTimeline(timeline) {
    return (app.graph?._nodes ?? []).includes(timeline);
}

function recipeDraftText(draft, recipe) {
    const values = draft?.values?.[String(recipe.id)];
    return typeof values?.prompt_text === "string" ? values.prompt_text : null;
}

function markPreparedRecipe(recipe, timeline, key) {
    recipe.properties = recipe.properties || {};
    // Only context identity; the actual prompt stays in the normal editable
    // widget, saved/restored by OBVPM next_draft and clip Recipe.
    recipe.properties.director_recipe_prepared_for = {timeline_id: timeline.id, key};
}

function setRecipeText(recipe, value, reason) {
    const widget = recipe.widgets?.find(w => w.name === "prompt_text");
    if (!widget || widget.value === value) return false;
    widget.value = value;
    widget.callback?.(widget.value, app.canvas, recipe, widget);
    recipe.setDirtyCanvas?.(true, true);
    app.graph?.change?.();
    app.graph?.setDirtyCanvas?.(true, true);
    console.log(`[OBVPM Director] Recipe #${recipe.id}: ${reason}`);
    return true;
}

// A new operation changes timeline.next while the purple NEXT RUN is selected.
// Revisiting an existing reservation with its own next_draft must NOT clear it.
// Never clear a historical clip and never assume an unrecognized/missing
// timeline or multiple Recipe nodes can be safely synchronized.
function watchRecipeReservations() {
    const recipes = (app.graph?._nodes ?? []).filter(isRecipePromptNode);
    for (const timeline of app.graph?._nodes ?? []) {
        if (!isTimelineNode(timeline)) continue;
        const current = timelineReservationState(timeline);
        if (!current) {
            cancelTimelineTimer(reservationPending, timeline);
            reservationSeen.delete(timeline);
            for (const recipe of recipes) if (reservationArmed.get(recipe)?.timeline === timeline) reservationArmed.delete(recipe);
            continue;
        }
        if (current.queueInjected) {
            cancelTimelineTimer(reservationPending, timeline);
            continue;
        }
        const previous = reservationSeen.get(timeline);
        const switched = !sameTimelineContext(previous, current);
        // Treat initial load, project change and track change as a baseline,
        // not an operation. In particular don't erase the workflow-wide draft.
        const suppressEnter = switched ? !!previous && !current.selected :
            !!previous.suppressEnter && !current.selected && previous.key === current.key;
        reservationSeen.set(timeline, {selected: current.selected, key: current.key,
            trackId: current.trackId, projectKey: current.projectKey, suppressEnter});
        if (switched) {
            cancelTimelineTimer(reservationPending, timeline);
            for (const recipe of recipes) if (reservationArmed.get(recipe)?.timeline === timeline) reservationArmed.delete(recipe);
            continue;
        }
        // A clear/X or toggling off an active pin must not unlock either gate.
        if (!current.activePin || !current.selected) {
            cancelTimelineTimer(reservationPending, timeline);
            continue;
        }
        const entered = !previous.selected;
        const newOperation = previous.key !== current.key;
        if ((!entered && !newOperation) || (previous.suppressEnter && !newOperation)) continue;
        cancelTimelineTimer(reservationPending, timeline);
        const timer = setTimeout(() => {
            reservationPending.delete(timeline);
            if (!stillLiveTimeline(timeline)) return;
            const settled = timelineReservationState(timeline);
            if (!settled?.selected || !settled.activePin || settled.queueInjected || settled.key !== current.key) return;
            if (recipes.length !== 1) return;
            const nowRecipes = (app.graph?._nodes ?? []).filter(isRecipePromptNode);
            if (nowRecipes.length !== 1) return;
            const recipe = nowRecipes[0];
            const saved = recipeDraftText(settled.draft, recipe);
            const prepared = recipe.properties?.director_recipe_prepared_for;
            // Old prepared keys have no track/project. Preserve a nonempty
            // saved draft when upgrading, rather than treating it as stale.
            let preparedIdentity = null;
            try { preparedIdentity = JSON.parse(prepared?.key ?? "null"); } catch (_) {}
            const previousDifferent = prepared?.timeline_id === timeline.id &&
                preparedIdentity?.track === settled.trackId && preparedIdentity.project === settled.projectKey &&
                prepared.key !== settled.key;
            const fresh = entered ? (!String(saved ?? "").trim() || previousDifferent) : newOperation;
            if (!fresh) {
                reservationArmed.delete(recipe);
                return;
            }
            setRecipeText(recipe, "", "new timeline reservation — old prompt cleared");
            resetMaterializedShotStates("new purple timeline reservation");
            reservationArmed.set(recipe, {timeline, key: current.key});
        }, 750);
        reservationPending.set(timeline, timer);
    }
}

// Observe the edited video track only. A mere track switch/reorder is not
// an Add to Timeline. Legacy empty sequences still baseline the first V1.
function rootTrackState(node) {
    if (!isTimelineNode(node)) return null;
    const parsed = timelineReservationState(node);
    if (parsed) return parsed;
    const raw = node.widgets?.find(w => w.name === "sequence")?.value;
    const pin = node.widgets?.find(w => w.name === "pin_state")?.value;
    if (typeof raw !== "string" || raw.trim() || String(pin ?? "").trim()) return null;
    return {
        selected: node.properties?.obvpm_tl_next_sel === true,
        trackId: "V1", videoPaths: [], allVideoPaths: [], projectKey: null,
        key: "root:empty-legacy", activePin: false, queueInjected: false,
    };
}

function appendedRootTake(before, after) {
    if (!Array.isArray(before) || !Array.isArray(after)
        || after.length !== before.length + 1) return false;
    if (before.some((path, i) => path !== after[i])) return false;
    const added = after.at(-1);
    return !!added && !before.includes(added);
}

function watchRootAdvancement() {
    const recipes = (app.graph?._nodes ?? []).filter(isRecipePromptNode);
    for (const timeline of app.graph?._nodes ?? []) {
        if (!isTimelineNode(timeline)) continue;
        const current = rootTrackState(timeline);
        if (!current) {
            cancelTimelineTimer(rootPending, timeline);
            rootTrackSeen.delete(timeline);
            continue;
        }
        if (current.queueInjected) {
            cancelTimelineTimer(rootPending, timeline);
            // Do not mistake a change during native queue serialization for
            // a new root when its temporary plan disappears.
            rootTrackSeen.delete(timeline);
            continue;
        }
        const previous = rootTrackSeen.get(timeline);
        rootTrackSeen.set(timeline, current);
        if (!sameTimelineContext(previous, current)) {
            cancelTimelineTimer(rootPending, timeline);
            continue;
        }
        const addedPath = current.videoPaths.at(-1);
        const added = appendedRootTake(previous.videoPaths, current.videoPaths) &&
            !previous.allVideoPaths.includes(addedPath);
        if (!current.selected || current.activePin) cancelTimelineTimer(rootPending, timeline);
        if (!added || previous.activePin || current.activePin || !current.selected || recipes.length !== 1) continue;
        cancelTimelineTimer(rootPending, timeline);
        const rootKey = current.key;
        const timer = setTimeout(() => {
            rootPending.delete(timeline);
            if (!stillLiveTimeline(timeline)) return;
            const settled = timelineReservationState(timeline);
            if (!settled?.selected || settled.activePin || settled.queueInjected ||
                settled.key !== rootKey || settled.videoPaths.at(-1) !== addedPath) return;
            const nowRecipes = (app.graph?._nodes ?? []).filter(isRecipePromptNode);
            if (nowRecipes.length !== 1) return;
            const recipe = nowRecipes[0];
            setRecipeText(recipe, "", "new root after appended timeline take — prompt cleared");
            resetMaterializedShotStates("new root after appended timeline take");
            reservationArmed.set(recipe, {timeline, key: rootKey});
        }, 750);
        rootPending.set(timeline, timer);
    }
}

function autoCommitNewRecipe(editor, state, wasFrozen) {
    if (wasFrozen || state?.materialized !== true) return false;
    const prompt = state?.shot_h3_prompt;
    if (typeof prompt !== "string" || !prompt.trim()) return false;
    const recipes = (app.graph?._nodes ?? []).filter(isRecipePromptNode);
    if (recipes.length !== 1) return false;
    const recipe = recipes[0];
    const armed = reservationArmed.get(recipe);
    if (!armed) return false;
    const active = timelineReservationState(armed.timeline);
    if (!active?.selected || active.key !== armed.key) return false;
    // A hand-edited or already prepared Recipe is authoritative. Never
    // replace it automatically — use the explicit Apply button instead.
    const widget = recipe.widgets?.find(w => w.name === "prompt_text");
    if (!widget || String(widget.value ?? "").trim()) return false;
    const updated = setRecipeText(recipe, prompt,
        `automatically prepared from Shot Editor #${editor.id} (NEXT RUN only)`);
    if (updated) {
        markPreparedRecipe(recipe, armed.timeline, armed.key);
        reservationArmed.delete(recipe);
    }
    return updated;
}

// Explicit project-template reset. Unlike Re-analyze/Recompose or the
// timeline.next unfreeze, this *erases the stored text* as well as the gates.
// Deliberately limited to Director-owned materialized widgets: the user's
// current Request Builder direction, references, model settings and OBVPM
// timeline/sidecars remain untouched.
function clearDirectorMaterializedData() {
    let snapshots = 0;
    let editors = 0;
    for (const node of allDirectorGraphNodes().map(e => e.node)) {
        if (isAnalysisSnapshotNode(node)) {
            applyWidgetValues(node, {
                snapshot_raw_analysis: "",
                snapshot_director_context: "",
                materialized: false,
            }, ["snapshot_raw_analysis", "snapshot_director_context", "materialized"]);
            snapshots++;
        } else if (isShotStateNode(node)) {
            applyWidgetValues(node, {
                shot_direction: "",
                shot_h3_prompt: "",
                shot_analysis: "",
                shot_gen2_thinking: "",
                shot_gen2_raw_json: "",
                shot_validation: "",
                materialized: false,
            }, ["shot_direction", "shot_h3_prompt", "shot_analysis",
                "shot_gen2_thinking", "shot_gen2_raw_json", "shot_validation", "materialized"]);
            node.__directorValidationFresh = false;
            editors++;
        }
    }
    for (const node of allDirectorGraphNodes().map(e => e.node)) {
        if ((node?.comfyClass === "H3DirectorRequestBuilder" || ((node?.comfyClass === "H3DirectorContextRequestBuilder" || node?.comfyClass === "H3DirectorContextRequestBuilderVanilla") || node?.comfyClass === "H3DirectorContextRequestBuilderBundle")) || (node?.type === "H3DirectorRequestBuilder" || ((node?.type === "H3DirectorContextRequestBuilder" || node?.type === "H3DirectorContextRequestBuilderVanilla") || node?.type === "H3DirectorContextRequestBuilderBundle"))
            || node?.comfyClass === "H3DirectorAnalysisCompose" || node?.type === "H3DirectorAnalysisCompose") {
            updateReferenceStatus(node, "○ Reference roles: awaiting new analysis");
        }
    }
    console.log(
        `[OBVPM Director] cleared stored Director context: ${snapshots} Analysis Snapshot(s), ` +
        `${editors} Shot Editor(s); current inputs and OBVPM timeline preserved.`
    );
    app.graph?.change?.();
    app.graph?.setDirtyCanvas?.(true, true);
    return { snapshots, editors };
}

function requestDirectorContextReset() {
    const ok = window.confirm(
        "Reset ALL saved Director state in this workflow?\n\n" +
        "Clear saved Analysis, Director Context, Shot Direction, H3 Prompt and Shot Analysis " +
        "in all Director Snapshot / Shot Editor nodes, then unlock both passes.\n\n" +
        "Current Request Builder inputs, reference connections, models and OBVPM timeline " +
        "will NOT be modified.\n\n" +
        "Finish or cancel queued/running jobs before resetting: old results could refill " +
        "the fields. Save the copied workflow after clearing."
    );
    if (!ok) return;
    clearDirectorMaterializedData();
}

function resetMaterializedShotStates(reason) {
    let changedEditors = 0;
    let changedSnapshots = 0;
    for (const node of allDirectorGraphNodes().map(e => e.node)) {
        if (isShotStateNode(node) && setMaterialized(node, false)) changedEditors++;
        if (isAnalysisSnapshotNode(node)) {
            if (setMaterialized(node, false)) changedSnapshots++;
            const host=allDirectorGraphNodes().find(e=>e.node===node)?.host;
            if(coreSnapshotBindings.has(host))clearCoreSnapshot(node,false);
        }
    }
    if (changedEditors || changedSnapshots) {
        for (const node of allDirectorGraphNodes().map(e => e.node)) {
            if ((node?.comfyClass === "H3DirectorRequestBuilder" || ((node?.comfyClass === "H3DirectorContextRequestBuilder" || node?.comfyClass === "H3DirectorContextRequestBuilderVanilla") || node?.comfyClass === "H3DirectorContextRequestBuilderBundle")) || (node?.type === "H3DirectorRequestBuilder" || ((node?.type === "H3DirectorContextRequestBuilder" || node?.type === "H3DirectorContextRequestBuilderVanilla") || node?.type === "H3DirectorContextRequestBuilderBundle"))
                || node?.comfyClass === "H3DirectorAnalysisCompose" || node?.type === "H3DirectorAnalysisCompose") {
                updateReferenceStatus(node, "○ Reference roles: new timeline context — re-analyze");
            }
        }
        console.log(
            `[OBVPM Director] new Timeline generation context (${reason}); ` +
            `reset ${changedEditors} Shot Editor(s) and ${changedSnapshots} Analysis Snapshot(s).`
        );
    }
}

function canonical(value) {
    if (Array.isArray(value)) return value.map(canonical);
    if (value && typeof value === "object") {
        const out = {};
        for (const key of Object.keys(value).sort()) out[key] = canonical(value[key]);
        return out;
    }
    return value;
}

// Legacy workspaces without a Recipe Prompt retain their pin-triggered
// unlock, but use the same track-aware semantic identity. With a Recipe,
// watchRecipeReservations alone may unlock. No native OBVPM hooks changed.
const timelineSeen = new WeakMap();
const pendingReset = new WeakMap();
function watchTimelineNext() {
    for (const node of app.graph?._nodes ?? []) {
        if (!isTimelineNode(node)) continue;
        const current = timelineReservationState(node);
        if (!current) {
            cancelTimelineTimer(pendingReset, node);
            timelineSeen.delete(node);
            continue;
        }
        if (current.queueInjected) {
            cancelTimelineTimer(pendingReset, node);
            continue;
        }
        const previous = timelineSeen.get(node);
        timelineSeen.set(node, current);
        if (!sameTimelineContext(previous, current)) {
            cancelTimelineTimer(pendingReset, node);
            continue;
        }
        if (previous.key === current.key) continue;
        cancelTimelineTimer(pendingReset, node);
        if ((app.graph?._nodes ?? []).some(isRecipePromptNode) || !current.activePin) continue;
        const timer = setTimeout(() => {
            pendingReset.delete(node);
            if (!stillLiveTimeline(node) || (app.graph?._nodes ?? []).some(isRecipePromptNode)) return;
            const settled = timelineReservationState(node);
            if (!settled?.activePin || settled.queueInjected || settled.key !== current.key) return;
            resetMaterializedShotStates("timeline.next changed (active pin)");
        }, 500);
        pendingReset.set(node, timer);
    }
}

function refreshAnalysis(snapshot) {
    if(snapshot)snapshot.__directorLegacyShotFallback=false;
    setMaterialized(snapshot,false);
    for (const builder of upstreamRequestBuilders(snapshot)) updateReferenceStatus(builder,"○ Reference roles: waiting for refreshed Pass #1");
    for (const editor of downstreamEditors(snapshot)) { setMaterialized(editor,false); editor.__directorValidationFresh = false; }
    app.graph?.change?.();
}
function widgetOf(node,name) { return node?.widgets?.find(w => w.name === name); }
function writeControl(node,w,value) {
    if (!w || w.value === value) return;
    w.value=value; w.callback?.(value,app.canvas,node,w); node.setDirtyCanvas?.(true,true);
    app.graph?.change?.();
}
function isCore(node) { return !!node?.subgraph && (node.properties?.obvpm_director_core === true || node.subgraph.name === "H3 Director Core (obvpm)"); }
// Fixed-height, two-line readout on the Core. DOM widgets wrap text instead
// of the native single-line string input's ellipsis. Never serialize readouts.
function addCoreReadout(node, name, initial) {
    if (typeof document !== "undefined" && typeof node.addDOMWidget === "function") {
        const row=document.createElement("div"), label=document.createElement("div"), text=document.createElement("div");
        const height=42;
        row.style.cssText="box-sizing:border-box;width:100%;height:42px!important;min-height:42px!important;max-height:42px!important;display:grid;grid-template-columns:minmax(0, 38%) minmax(0,1fr);gap:6px;align-items:center;overflow:hidden;--comfy-widget-min-height:42px;--comfy-widget-max-height:42px;";
        label.textContent=name;
        label.style.cssText="font:12px/15px sans-serif;color:var(--descrip-text,#aaa);padding-left:3px;";
        text.style.cssText="box-sizing:border-box;min-width:0;max-height:36px;line-height:15px;font-size:12px;padding:3px 7px;background:var(--comfy-input-bg,#292929);border-radius:4px;white-space:pre-wrap;overflow-wrap:anywhere;overflow:hidden;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;";
        row.append(label,text);
        if(typeof directorUI!=="undefined")directorUI.fixedLayout(row);
        const w=node.addDOMWidget(name,"director-core-readout",row,{serialize:false,margin:0,getMinHeight:()=>height,getMaxHeight:()=>height,getHeight:()=>height});
        if (w) {
            w.serialize=false; w.__directorReadout={text,value:undefined};
            updateReadout(node,w,initial);
            return w;
        }
    }
    const w=node.addWidget("text",name,initial,null,{serialize:false,readOnly:true});
    if(w) w.disabled=true;
    return w;
}
function updateReadout(node,w,value) {
    if (!w) return;
    const readout=w.__directorReadout;
    if (readout) {
        if (readout.value===value) return;
        readout.value=value;
        readout.text.textContent=String(value??"");
        readout.text.title=String(value??"");
        if(w.name==="Director Status") {
            const state=String(value??"");
            readout.text.style.color=/^PASS(?:\s|$)/.test(state)?"#86c597":/^(?:SAVED )?FAIL(?:\s|$)/.test(state)?"#e99b96":/^(?:SAVED )?WARNING(?:\s|$)/.test(state)?"#ddc077":"";
        }
    } else {
        if (w.value === value) return;
        w.value=value;
    }
    node.setDirtyCanvas?.(true,true);
}
// Read only the outermost saved Analyst JSON object. Mirror the backend's
// mild fence/prose/one redundant closing-brace tolerance, without accepting
// nested fragments or inventing a fallback direction.
function parseSavedAnalyst(raw) {
    let text = String(raw ?? "").trim();
    text = text.replace(/^```(?:json)?\s*\n?/i, "").replace(/\n?```\s*$/, "").trim();
    const start = text.indexOf("{");
    if (start < 0 || /[{}\[\]]/.test(text.slice(0,start))) return null;
    let depth = 0, quoted = false, escaped = false;
    for (let i = start; i < text.length; i++) {
        const ch = text[i];
        if (quoted) {
            if (escaped) escaped = false;
            else if (ch === "\\") escaped = true;
            else if (ch === '"') quoted = false;
            continue;
        }
        if (ch === '"') quoted = true;
        else if (ch === "{") depth++;
        else if (ch === "}" && --depth === 0) {
            const tail = text.slice(i+1).trim();
            if (tail !== "}" && /[{}\[\]]/.test(tail)) return null;
            try { return JSON.parse(text.slice(start,i+1)); } catch (_) { return null; }
        }
    }
    return null;
}
function passOneDirection(snapshot, editor = null) {
    const raw = widgetOf(snapshot,"snapshot_raw_analysis")?.value;
    let analysis = parseSavedAnalyst(raw);
    let normalized = false;
    const frozen = widgetOf(snapshot,"materialized")?.value === true;
    // Saved normalized analysis is a secondary, explicitly labeled source.
    // Never present an older Shot Editor result as a newly pending Pass #1.
    if ((!analysis || !analysis.intent) && (frozen || snapshot?.__directorLegacyShotFallback===true) && widgetOf(editor,"materialized")?.value === true) {
        analysis = parseSavedAnalyst(widgetOf(editor,"shot_analysis")?.value);
        normalized = !!analysis;
    }
    if (!analysis || !analysis.intent || typeof analysis.intent !== "object") return "";
    const out = [normalized ? "Saved Pass #1 · Composer-normalized analysis (raw snapshot unavailable)" : frozen
        ? "Captured Pass #1 · Analyst direction (before Composer normalization)"
        : "Previous Pass #1 · refresh pending (not a new analysis)"];
    const fields = (object, keys) => keys.flatMap(([key,label]) => {
        const v = object?.[key];
        return typeof v === "string" && v.trim() ? [`${label}: ${v.trim()}`] : [];
    });
    const section = (title, lines) => { if (lines.length) out.push("",title,...lines); };
    const subjectLines = (Array.isArray(analysis.subjects) ? analysis.subjects : []).flatMap(item => {
        const sid = Number(item?.subject);
        if (!Number.isInteger(sid) || sid < 1) return [];
        const cid = /^C[1-3]$/.test(String(item.character_id)) ? "Character " + String(item.character_id).slice(1) : "";
        const pics = (Array.isArray(item.source_pictures) ? item.source_pictures : []).map(Number).filter(n=>Number.isInteger(n)&&n>0).map(n=>`<Picture ${n}>`).join(", ");
        return [`${cid ? cid + " → " : ""}<Subject ${sid}>${item.name ? " · " + item.name : ""}${item.kind ? " · " + item.kind : ""}${pics ? " · " + pics : " · No native Pictures"}`, ...fields(item,[["description","Description"],["director_description","Director description"]])];
    });
    section("Subjects (as reported by this analysis)",subjectLines.length ? subjectLines : ["No Subjects in captured analysis."]);
    section("Direction",fields(analysis.intent, [["user_action_anchor","User action"],["story_goal","Goal"],["micro_scene_concept","Concept"],["specific_story_beat","Beat"],["dominant_action","Action"],["interpersonal_dynamic","Interaction"],["start_state_assumption","Start"],["behavior_progression","Progression"],["micro_motion_progression","Micro-motion"],["end_state","End"]]));
    for (const track of Array.isArray(analysis.performance_tracks) ? analysis.performance_tracks : []) {
        const lines = fields(track, [["user_owned_action","Action"],["start_state","Start"],["motion_details","Performance"],["response_to","Response"],["timing","Timing"],["end_state","End"]]);
        section(`Performance · ${typeof track?.actor_id === "string" ? track.actor_id : "Actor"}`,lines);
    }
    for (const interaction of Array.isArray(analysis.interaction_dynamics) ? analysis.interaction_dynamics : []) {
        section("Coordination",fields(interaction,[["shared_action","Shared action"],["coordination","Coordination"],["timing_relation","Timing"],["contact_or_spacing","Contact / spacing"]]));
    }
    section("Camera & sound",fields(analysis.intent,[["camera_intent","Camera"],["shot_scale","Scale"],["framing_transition","Framing"],["visibility_notes","Visibility"],["dialogue_plan","Dialogue"],["sound_plan","Sound"]]));
    if (out.length === 1) return "";
    return out.join("\n");
}
function viewPassOneDirection(snapshot, editor = null) {
    const content = passOneDirection(snapshot, editor);
    if (!content) return recipeNotice("No readable Pass #1 direction captured. Run DIRECT with the Analysis Snapshot unfrozen, or inspect the saved analysis inside the Core.");
    viewSavedGen2Trace(snapshot ?? editor,null,"Pass #1 Direction",content);
}
function corePassOneSources(host) {
    const snapshot = graphNodes(host?.subgraph).find(isAnalysisSnapshotNode);
    const editors = directorReachable(host,false).filter(isShotStateNode);
    return { snapshot, editor: editors.length === 1 ? editors[0] : null };
}
function passOnePreview(content) {
    if (!content) return "No analysis captured · run DIRECT";
    const lines = content.split("\n");
    const line = lines.find(l => l.startsWith("Action: ")) ?? lines.find(l => l.startsWith("Beat: ")) ?? lines.find(l => l.startsWith("Progression: ")) ?? lines.find(l => l.startsWith("Concept: ")) ?? lines.find(l => l.startsWith("Goal: ")) ?? lines.find(l => l.includes(": ")) ?? "Direction available";
    return (lines[0].startsWith("Previous") ? "Previous · " : lines[0].startsWith("Saved") ? "Saved · " : "") + line.replace(/^[^:]+: /, "");
}
function attachPassOneReadout(node) {
    if (node.__directorPassOneReadout) return node.__directorPassOneReadout;
    if (typeof document !== "undefined" && typeof node.addDOMWidget === "function") {
        const element = document.createElement("textarea");
        element.readOnly = true; element.spellcheck = false;
        element.value = "No analysis captured · run DIRECT";
        element.style.cssText = "box-sizing:border-box;width:100%;height:240px;min-height:240px;max-height:240px;resize:none;white-space:pre-wrap;overflow:auto;background:var(--comfy-input-bg,#222);color:var(--input-text,#eee);font:12px/1.4 monospace;padding:8px;--comfy-widget-min-height:240px;--comfy-widget-max-height:240px;";
        const w = node.addDOMWidget("Pass #1 Direction","director-pass-one-readout",element,{serialize:false,getMinHeight:()=>240,getMaxHeight:()=>240,getHeight:()=>240});
        w.serialize = false;
        node.__directorPassOneReadout = {widget:w,element};
    } else {
        const w = node.addWidget("text","Pass #1 Direction","No analysis captured · run DIRECT",null,{serialize:false,readOnly:true});
        if (w) w.disabled=true;
        node.__directorPassOneReadout={widget:w};
    }
    return node.__directorPassOneReadout;
}
function updatePassOneReadout(node, content) {
    const r = attachPassOneReadout(node);
    const value = content || "No analysis captured · run DIRECT";
    if (r.element) {
        if (r.element.value !== value) r.element.value = value;
    } else updateReadout(node,r.widget,value);
}
function coreFingerprint(host,snapshot,editor) {
    const builders=upstreamRequestBuilders(snapshot);
    const sources=new Set(builders);
    for (const b of builders) {
        const graph=b.graph??app.graph;
        for (const input of b.inputs??[]) {
            const link=getGraphLink(graph,input.link);
            const sourceId=linkEnd(link,true)[0];
            const source=sourceId==null?null:graph?.getNodeById?.(sourceId);
            if (source) sources.add(source);
        }
    }
    // A local cleanup barrier is transparent to the reference context, but
    // both its controls and the upstream Prepare/Budget settings matter.
    for (const n of [...sources]) {
        if (n.type !== "H3DirectorVRAMCleanup") continue;
        const graph=n.graph??app.graph;
        for (const input of n.inputs??[]) {
            const id=linkEnd(getGraphLink(graph,input.link),true)[0];
            const source=id==null?null:graph?.getNodeById?.(id);
            if(source) sources.add(source);
        }
    }
    // Include the optional pixel budget connected to Context Prepare. Changes
    // must mark a captured validation stale without touching either gate.
    for (const n of [...sources]) {
        if (!["H3DirectorContextPrepare", "H3DirectorContextPrepareBundle"].includes(n.type)) continue;
        const graph=n.graph??app.graph;
        const input=n.inputs?.find(i=>i.name==="vision_budget");
        const id=linkEnd(getGraphLink(graph,input?.link),true)[0];
        const source=id==null?null:graph?.getNodeById?.(id);
        if (source) sources.add(source);
    }
    // Include immediate graph-visible inputs (not generated image pixels), plus
    // the model settings and reference links. Never hash captured diagnostics.
    const internal=graphNodes(host.subgraph).filter(n=>/LlamaCpp|H3DirectorOpenAIGenerate|^OllamaImageList_(?:Generate|Connectivity|Options)$/.test(n.type ?? ""));
    // Shared Ollama controls may live outside Core so the same URL/model and
    // exact Analyst options feed the Vision Budget without a graph cycle.
    for (const n of internal) if(n.type==="OllamaImageList_Generate") {
        for (const key of ["url","model","options"]) {
            const source=coreInputSource(host,n,key)?.node;
            if(source) sources.add(source);
        }
    }
    const relevant=[...new Set([...sources,...internal])];
    return JSON.stringify(relevant.map(n=>[n.type,n.id,(n.inputs??[]).map(i=>[i.name,i.link]),(n.widgets??[]).filter(w=>!w.name?.includes("status") && w.options?.serialize!==false && w.type!=="button" && w.kind!=="button" && typeof w.value!=="object").map(w=>[w.name,w.value])]));
}
// AUTO-NORMALIZED is evidence of a correction, not proof of validity.
// The validator has already checked the final prompt; never downgrade a FAIL.
function validationOutcome(report) {
    const lines=String(report??"").split(/\r?\n/);
    const has=prefix=>lines.some(l=>new RegExp("^"+prefix+"(?:\\s|$)").test(l));
    const repaired=has("AUTO-NORMALIZED");
    if (has("FAIL")) return {state:"FAIL",repaired};
    if (has("WARNING")) return {state:"WARNING",repaired};
    if (has("PASS")) return {state:"PASS",repaired};
    return {state:"UNKNOWN",repaired};
}
function coreStatus(host,snapshot,editor,compatible,configurationIssue="") {
    if (configurationIssue) return "FAIL · "+configurationIssue+" — View Status";
    if (!compatible) return "FAIL · missing/incompatible Core nodes or connections — View Status";
    if (!editor) return "WARNING · connect Shot Editor";
    if (widgetOf(snapshot,"materialized")?.value === true && !snapshotComplete(snapshot)) return "FAIL · frozen snapshot incomplete — turn Pass #1 OFF";
    if (widgetOf(editor,"materialized")?.value === true && manualApprovalMatches(editor)) return "MANUAL APPLIED · View Status";
    if (!widgetOf(snapshot,"materialized")?.value || !widgetOf(editor,"materialized")?.value) return "IDLE · DIRECT / analysis pending";
    const validation=String(widgetOf(editor,"shot_validation")?.value ?? "");
    const prompt=String(widgetOf(editor,"shot_h3_prompt")?.value ?? "");
    if (!validation || !prompt) return "IDLE · no validation captured";
    const outcome=validationOutcome(validation);
    if (editor.__directorValidationFresh !== true) {
        if (outcome.state==="FAIL") return "SAVED FAIL · View Status";
        if (outcome.state==="WARNING") return "SAVED WARNING · View Status";
        return "SAVED · run DIRECT to refresh validation";
    }
    if (editor.__directorValidatedPrompt !== prompt) return "WARNING · prompt edited; not revalidated";
    if (outcome.state==="FAIL") return "FAIL · H3 validation — View Status";
    if (outcome.state==="WARNING") return outcome.repaired?"WARNING · normalized; notices remain — View Status":"WARNING · continuity / validation notices — View Status";
    if (outcome.state==="PASS") return outcome.repaired?"PASS · repaired — View Status":"PASS · H3 prompt validation";
    return "WARNING · unrecognized validation report — View Status";
}
// Native Ollama ImageList uses a separate Connectivity and Options node.
// Resolve by link, not node array order (which can change on copy/paste).
function coreInputSource(host,node,name) {
    const graph=host.subgraph;
    const input=node?.inputs?.find(i=>i.name===name);
    const link=getGraphLink(graph,input?.link);
    const [id,slot]=linkEnd(link,true);
    if (id==null) return null;
    if (String(id)==="-10") {
        const parent=host.graph??app.graph;
        const [externalId,externalSlot]=linkEnd(getGraphLink(parent,host.inputs?.[slot]?.link),true);
        const external=graphNodes(parent).find(n=>String(n.id)===String(externalId));
        return external ? {node:external,slot:externalSlot} : null;
    }
    const source=graphNodes(graph).find(n=>String(n.id)===String(id));
    return source ? {node:source,slot} : null;
}
function coreInputLinked(host,node,name) {
    const input=node?.inputs?.find(i=>i.name===name);
    const [id,slot]=linkEnd(getGraphLink(host.subgraph,input?.link),true);
    return String(id)==="-10" ? host.inputs?.[slot]?.link!=null : !!coreInputSource(host,node,name);
}
function coreOllamaStringConfigured(host,node,name) {
    const input=node.inputs?.find(i=>i.name===name);
    if(input?.link==null) return !!String(widgetOf(node,name)?.value??"").trim();
    const source=coreInputSource(host,node,name);
    if(!source) return coreInputLinked(host,node,name);
    if(source.node.type!=="OllamaImageList_Connectivity") return true; // dynamic STRING source: basic wiring only
    return source.node.outputs?.[source.slot]?.name===name && !!String(widgetOf(source.node,name)?.value??"").trim();
}
function coreSeedTarget(host,gen) {
    if(gen?.type==="OllamaImageList_Generate") {
        const source=coreInputSource(host,gen,"options")?.node;
        return source?.type==="OllamaImageList_Options" ? source : null;
    }
    return gen;
}
function coreCompatibility(host,nodes,snapshot,status,generators,checkConfiguration=true) {
    const wired=(n,keys)=>keys.every(key=>n?.inputs?.some(i=>i.name===key && i.link!=null));
    const generatorCompatible=n=>{
        if(n.type==="OllamaImageList_Generate") {
            return coreInputLinked(host,n,"system") && coreInputLinked(host,n,"prompt") &&
                (!checkConfiguration || (coreOllamaStringConfigured(host,n,"url") && coreOllamaStringConfigured(host,n,"model")));
        }
        if(n.type==="H3DirectorOpenAIGenerate") return wired(n,["system","prompt"]) && (!checkConfiguration || (!!String(widgetOf(n,"base_url")?.value??"").trim() && !!String(widgetOf(n,"model")?.value??"").trim()));
        if(n.type==="OllamaImageList_LlamaCppProfiledGenerate") return wired(n,["system","prompt","model_profile","prefill_profile","hardware_profile"]);
        if(!wired(n,["system","prompt","session"])) return false;
        const link=getGraphLink(host.subgraph,n.inputs.find(i=>i.name==="session").link);
        const id=linkEnd(link,true)[0];
        const session=nodes.find(v=>String(v.id)===String(id));
        return ["LlamaCppMtmd_CreateSession","LlamaCppMtmd_CreateRuntimeSession"].includes(session?.type) && wired(session,["model_profile","prefill_profile","hardware_profile"]) && widgetOf(n,"session_unload")?.value===true;
    };
    return !!(snapshot && status && nodes.some(n=>n.type==="H3DirectorResponseValidator") && nodes.some(n=>n.type==="H3DirectorAnalysisCompose") && generators.length===2 && widgetOf(snapshot,"materialized") && host.inputs?.every(i=>i.link!=null) && generators.every(generatorCompatible));
}
function coreDiagnostics(host) {
    const nodes=graphNodes(host.subgraph), snapshot=nodes.find(isAnalysisSnapshotNode);
    const status=nodes.find(n=>n.type==="H3DirectorStatus" || n.comfyClass==="H3DirectorStatus");
    const editors=directorReachable(host,false).filter(isShotStateNode);
    const editor=editors.length===1?editors[0]:null;
    let generators=nodes.filter(n=>["OllamaImageList_LlamaCppProfiledGenerate","LlamaCppMtmd_Generate","H3DirectorOpenAIGenerate","OllamaImageList_Generate"].includes(n.type));
    const validator=nodes.find(n=>n.type==="H3DirectorResponseValidator");
    const analyst=coreInputSource(host,snapshot,"raw_analysis")?.node;
    const composer=coreInputSource(host,validator,"raw_response")?.node;
    const ordered=analyst!==composer && generators.includes(analyst) && generators.includes(composer);
    const usesOllama=generators.some(n=>n.type==="OllamaImageList_Generate");
    if(ordered && generators.length===2) generators=[analyst,composer];
    const wiringCompatible=(!usesOllama || (ordered && generators.length===2)) && coreCompatibility(host,nodes,snapshot,status,generators,false);
    const compatible=wiringCompatible && coreCompatibility(host,nodes,snapshot,status,generators);
    // Blank widgets are a setup issue, not a missing node. Keep the existing
    // compatibility result false, and do not mask structural failures.
    let configurationIssue="";
    if (wiringCompatible && !compatible) {
        const api=generators.filter(n=>n.type==="H3DirectorOpenAIGenerate");
        const ollama=generators.filter(n=>n.type==="OllamaImageList_Generate");
        const missingModel=api.some(n=>!String(widgetOf(n,"model")?.value??"").trim()) || ollama.some(n=>!coreOllamaStringConfigured(host,n,"model"));
        const missingUrl=api.some(n=>!String(widgetOf(n,"base_url")?.value??"").trim()) || ollama.some(n=>!coreOllamaStringConfigured(host,n,"url"));
        if (missingModel) configurationIssue="Model not configured";
        else if (missingUrl) configurationIssue="Endpoint not configured";
    }
    return {snapshot,status,editors,editor,generators,compatible,wiringCompatible,configurationIssue};
}
function buildCoreStatusReport(host) {
    const {snapshot,editor,editors,compatible,wiringCompatible,configurationIssue}=coreDiagnostics(host);
    const validation=String(widgetOf(editor,"shot_validation")?.value??"");
    const prompt=String(widgetOf(editor,"shot_h3_prompt")?.value??"");
    const snapshotFrozen=widgetOf(snapshot,"materialized")?.value===true;
    const editorFrozen=widgetOf(editor,"materialized")?.value===true;
    const current=snapshotFrozen&&snapshotComplete(snapshot)&&editorFrozen&&editor?.__directorValidationFresh===true&&editor.__directorValidatedPrompt===prompt&&!!prompt.trim();
    const out=["Director Status",coreStatus(host,snapshot,editor,compatible,configurationIssue),"", "Core compatibility (basic wiring, not backend version certification): "+(compatible?"PASS":wiringCompatible&&configurationIssue?"SETUP REQUIRED — "+configurationIssue:"FAIL — check Core nodes, inputs, sessions and connections"), "Connected Shot Editors: "+editors.length, "Analysis Snapshot: "+(!snapshot?"missing":snapshotFrozen?(snapshotComplete(snapshot)?"materialized":"incomplete frozen state"):"unfrozen / refresh pending"), "Shot Editor: "+(!editor?"not uniquely connected":editorFrozen?"materialized":"unfrozen / composition pending"), "", "H3 validation report · "+(current?"current captured result":"saved / not verified for current inputs and prompt")];
    if (!validation.trim()) out.push("No validation report captured. Run DIRECT to capture the validator result.");
    else {
        const outcome=validationOutcome(validation);
        if(outcome.repaired) out.push(outcome.state==="PASS"?"Normalization applied; final validator checks passed.":outcome.state==="WARNING"?"Normalization applied; advisory warnings remain.":"Normalization applied; remaining findings are not waived.");
        if (manualApprovalMatches(editor)) out.push("Manual approval recorded for this exact saved prompt. Original validation verdict follows.");
        out.push("",originalValidation(validation));
    }
    try {
        const ctx=JSON.parse(String(widgetOf(snapshot,"snapshot_director_context")?.value??""));
        const scaling=ctx?.continuity?.vision_input_scaling, p=scaling?.profile;
        if(p) {
            out.push("", "Vision Budget · captured with last analysis", `${p.profile} / ${p.quality} · ${p.image_count} image(s)`,
                `Picture / boundary caps: ${scaling.max_pixels_per_image} / ${scaling.max_pixels_per_boundary_image} px`, String(p.reason??""));
            if(Number.isFinite(p.free_vram_mib)) out.push(`Measured free / total VRAM: ${p.free_vram_mib} / ${p.total_vram_mib} MiB`);
        }
    } catch (_) { /* no saved context */ }
    return out.join("\n");
}
// dev12: One restore row for the exact raw Pass #1/context pair. The
// internal Snapshot remains the backend source of truth. No timeline writes.
const CORE_SNAPSHOT_ROW = "director_analysis_snapshot_v1";
const CORE_SNAPSHOT_PROOF = "director_snapshot_project_v1";
const coreSnapshotBindings = new WeakMap();
const coreProjectCache = new WeakMap();
const coreShotKeyCache = new WeakMap();
function coreSnapshotProject() {
    const timeline = uniqueTimeline(app.graph);
    if (!timeline) return null;
    try {
        const raw=String(widgetOf(timeline,"sequence")?.value??"");
        const cached=coreProjectCache.get(timeline);
        if(cached?.raw===raw)return cached.project;
        const doc=JSON.parse(raw);
        const project=typeof doc?.project?.id==="string" && doc.project.id ? doc.project.id : null;
        coreProjectCache.set(timeline,{raw,project});return project;
    } catch (_) { return null; }
}
function coreShotKey(editor) {
    if (!editor) return null;
    // Exclude the editable H3 prompt and both gates: manual edits/recompose
    // must not invalidate their own analysis. Compact, non-security fingerprint.
    const direction=widgetOf(editor,"shot_direction")?.value??"",analysis=widgetOf(editor,"shot_analysis")?.value??"";
    const cached=coreShotKeyCache.get(editor);
    if(cached?.direction===direction&&cached.analysis===analysis)return cached.key;
    const text=JSON.stringify([direction,analysis]);
    let a=2166136261,b=5381;
    for(let i=0;i<text.length;i++){a=Math.imul(a^text.charCodeAt(i),16777619);b=Math.imul(b,33)^text.charCodeAt(i);}
    const key=`${text.length}:${a>>>0}:${b>>>0}`;
    coreShotKeyCache.set(editor,{direction,analysis,key});return key;
}
function coreLoadedSelection() {
    const t=uniqueTimeline(app.graph);
    if(typeof t?.__obvpmTlSel!=="function")return undefined;
    try {
        if(typeof localStorage!=="undefined"&&localStorage.getItem("obvpm.tl.sync_settings")==="0")return undefined;
        const sel=t.__obvpmTlSel();
        return sel?.focus ? JSON.stringify([sel.track,sel.focus]) : null;
    } catch(_){return undefined;}
}
function coreSnapshotPair(snapshot) {
    const v=snapshotWidgetValues(snapshot);
    if (typeof v.materialized!=="boolean" || typeof v.snapshot_raw_analysis!=="string" || typeof v.snapshot_director_context!=="string") return null;
    if (!parseSavedAnalyst(v.snapshot_raw_analysis)?.intent) return null;
    try {const c=JSON.parse(v.snapshot_director_context);if(!c||typeof c!=="object"||Array.isArray(c))return null;} catch(_){return null;}
    return v;
}
function clearCoreSnapshot(snapshot, legacy=false) {
    if(!snapshot)return;
    snapshot.__directorLegacyShotFallback=legacy;
    const v=snapshotWidgetValues(snapshot);
    if(v.materialized || v.snapshot_raw_analysis || v.snapshot_director_context)
        applyWidgetValues(snapshot,{materialized:false,snapshot_raw_analysis:"",snapshot_director_context:""},["snapshot_raw_analysis","snapshot_director_context","materialized"]);
}
function coreSnapshotEnvelope(host) {
    const binding=coreSnapshotBindings.get(host);
    if(!binding)return "";
    const {snapshot,editor}=corePassOneSources(host);
    const pair=coreSnapshotPair(snapshot);
    if(!pair || binding.project!==coreSnapshotProject() || binding.editorKey!==coreShotKey(editor))return "";
    return JSON.stringify({schema:1,project:binding.project,shot:binding.editorKey,...pair});
}
function decodeCoreSnapshot(value) {
    if(typeof value!=="string"||!value)return null;
    try {
        const v=JSON.parse(value);
        if(v?.schema!==1 || !(v.project===null||typeof v.project==="string") || !(v.shot===null||typeof v.shot==="string") || typeof v.materialized!=="boolean" || typeof v.snapshot_raw_analysis!=="string" || typeof v.snapshot_director_context!=="string" || !parseSavedAnalyst(v.snapshot_raw_analysis)?.intent)return null;
        const ctx=JSON.parse(v.snapshot_director_context);
        return ctx&&typeof ctx==="object"&&!Array.isArray(ctx)?v:null;
    }catch(_){return null;}
}
function restoreCoreSnapshot(host,value) {
    const binding=coreSnapshotBindings.get(host);
    if(!binding)return;
    const {snapshot,editor}=corePassOneSources(host);
    if(!snapshot)return;
    const v=decodeCoreSnapshot(value), project=coreSnapshotProject();
    binding.project=project;
    binding.selection=coreLoadedSelection();
    if(v && v.project===project){
        binding.editorKey=v.shot;
        binding.pending=true;
        snapshot.__directorLegacyShotFallback=false;
        // Do not call the outer gate callback: Editor's gate is restored independently.
        applyWidgetValues(snapshot,v,["snapshot_raw_analysis","snapshot_director_context","materialized"]);
    }else{
        binding.editorKey=coreShotKey(editor);
        binding.pending=true;
        clearCoreSnapshot(snapshot,true);
    }
    binding.restoredPair=!!(v&&v.project===project);
}
function attachCoreSnapshotRestore(host,snapshot,editor) {
    if(!snapshot || !editor || !graphNodes(app.graph).includes(host) || !uniqueTimeline(app.graph))return;
    if(coreSnapshotBindings.has(host))return;
    const project=coreSnapshotProject(), editorKey=coreShotKey(editor);
    const proof=host.properties?.[CORE_SNAPSHOT_PROOF];
    const binding={project,editorKey,selection:coreLoadedSelection(),pending:false,restoredPair:false};
    coreSnapshotBindings.set(host,binding);
    // Old workflows can hold another project's raw snapshot. Only the new
    // serialization proof may authorize a raw pair on first attachment.
    if(!(proof?.schema===1 && proof.project===project && proof.shot===editorKey))clearCoreSnapshot(snapshot,!!binding.selection);
    const w=host.addWidget("text",CORE_SNAPSHOT_ROW,"",v=>restoreCoreSnapshot(host,v),{serialize:true});
    if(!w){coreSnapshotBindings.delete(host);return;}
    w.serialize=true;
    hideDirectorWidget(w);
    // A live getter avoids the polling race when OBVPM saves settings directly
    // after an execution. The native writer calls the callback after assignment.
    Object.defineProperty(w,"value",{configurable:true,enumerable:true,get:()=>coreSnapshotEnvelope(host),set:()=>{}});
    const previous=host.onSerialize;
    host.onSerialize=function(data){
        const result=previous?.apply(this,arguments);
        const value=coreSnapshotEnvelope(this), v=decodeCoreSnapshot(value);
        data.widgets_values_named={...(data.widgets_values_named??{}),[CORE_SNAPSHOT_ROW]:value};
        data.properties={...(data.properties??{})};
        if(v)data.properties[CORE_SNAPSHOT_PROOF]={schema:1,project:v.project,shot:v.shot};
        else delete data.properties[CORE_SNAPSHOT_PROOF];
        return result;
    };
    // Native 0.6.1 custom restore rows allow an explicit empty/legacy state
    // to clear the pair. Dry runs are pure. Preserve other custom hooks.
    if(typeof host.obvpmRestoreRows!=="function" && typeof host.obvpmRestoreApply!=="function"){
        host.obvpmRestoreRows=values=>{
            const from=coreSnapshotEnvelope(host), to=typeof values?.[CORE_SNAPSHOT_ROW]==="string"?values[CORE_SNAPSHOT_ROW]:"";
            const live=corePassOneSources(host).snapshot;
            const rows=[];
            if(from!==to || (to==="" && (widgetOf(live,"snapshot_raw_analysis")?.value || isFrozen(live))))rows.push({key:CORE_SNAPSHOT_ROW,what:"Director Pass #1 snapshot",from,to,checked:true});
            // Preserve the outer seed controls that native Restore previously read.
            for(const name of ["analysis_seed","editor_seed"]){
                const w=widgetOf(host,name),v=values?.[name];
                if(w&&typeof v==="number"&&Number.isFinite(v)&&w.value!==v)rows.push({key:name,what:name,from:w.value,to:v,checked:true});
            }
            return rows;
        };
        host.obvpmRestoreApply=(values,picked)=>{
            if(picked.has(CORE_SNAPSHOT_ROW))restoreCoreSnapshot(host,values?.[CORE_SNAPSHOT_ROW]);
            for(const name of ["analysis_seed","editor_seed"]){
                const w=widgetOf(host,name),v=values?.[name];
                if(picked.has(name)&&w&&typeof v==="number"&&Number.isFinite(v))writeControl(host,w,v);
            }
        };
    }
}
function syncCoreSnapshotBinding(host,snapshot,editor) {
    const b=coreSnapshotBindings.get(host);
    if(!b)return;
    const project=coreSnapshotProject(), key=coreShotKey(editor), selection=coreLoadedSelection();
    if(project!==b.project){
        clearCoreSnapshot(snapshot,key!==b.editorKey&&!!selection);
        b.project=project;b.editorKey=key;b.selection=selection;b.pending=false;return;
    }
    // Restore order can be Core then Editor or vice versa, within one native
    // apply. A restored pair must agree with the resulting Shot Editor.
    if(b.pending){
        b.pending=false;
        if(b.restoredPair && b.editorKey!==key)clearCoreSnapshot(snapshot,selection!==null);
        if(selection===null && !b.restoredPair)snapshot.__directorLegacyShotFallback=false;
        b.editorKey=key;b.selection=selection;
        return;
    }
    // Old sidecars without named outer widgets can skip the custom hook.
    // A changed saved Shot Editor is enough to revoke an unpaired raw state.
    // A native NEXT draft may omit the Director from its generation scope.
    // Never use the preceding clip's raw context for that draft.
    if(b.selection && selection===null && uniqueTimeline(app.graph)?.properties?.obvpm_tl_next_sel===true){
        clearCoreSnapshot(snapshot,false);b.editorKey=key;
    }else if(b.editorKey!==key){clearCoreSnapshot(snapshot,selection!==null);b.editorKey=key;}
    b.selection=selection;
}
function noteCoreSnapshotCapture(snapshot) {
    const host=allDirectorGraphNodes().find(e=>e.node===snapshot)?.host;
    const b=coreSnapshotBindings.get(host);
    snapshot.__directorLegacyShotFallback=false;
    if(b){b.project=coreSnapshotProject();b.editorKey=coreShotKey(corePassOneSources(host).editor);b.selection=coreLoadedSelection();b.pending=false;}
}
function noteCoreShotCapture(editor) {
    for(const {node:host} of allDirectorGraphNodes()){
        const b=coreSnapshotBindings.get(host);
        if(!b || corePassOneSources(host).editor!==editor)continue;
        b.project=coreSnapshotProject();b.editorKey=coreShotKey(editor);b.selection=coreLoadedSelection();b.pending=false;
    }
}

function syncDirectorCore() {
    if (app.configuringGraph) return;
    for (const {node:host} of allDirectorGraphNodes()) {
        if (!isCore(host)) continue;
        const {snapshot,status,editors,editor,generators,compatible,configurationIssue}=coreDiagnostics(host);
        if (!host.__directorCoreControls) {
            const controls={}; host.__directorCoreControls=controls;
            for (const [name,index] of [["analysis_seed",0],["editor_seed",1]]) {
                const gen=generators[index]; const target=coreSeedTarget(host,gen); const seed=widgetOf(target,"seed");
                if (seed) controls[name]=host.addWidget("number",name,seed.value,v=>{
                    const current=coreSeedTarget(host,coreDiagnostics(host).generators[index]);
                    if(current) writeControl(current,widgetOf(current,"seed"),v);
                },{...(seed.options||{}),serialize:false,step:1,precision:0});
            }
            controls.freeze=host.addWidget("toggle","materialized",!!widgetOf(snapshot,"materialized")?.value,v=>{
                // Resolve the CURRENT graph on click; never capture a stale snapshot.
                const current=coreDiagnostics(host);
                if (!current.snapshot) return;
                const wasFrozen=isFrozen(current.snapshot);
                setMaterialized(current.snapshot,!!v);
                if (wasFrozen && v===false) {
                    for(const e of current.editors) {
                        setMaterialized(e,false);e.__directorValidationFresh=false;
                        syncExecutionPlan(e,true);
                    }
                }
                app.graph?.change?.();
            },{serialize:false});
            directorWidgetTip(controls.analysis_seed, "Seed for Generate #1. For Ollama Options, enable use_seed. Open both gates to run fresh analysis.");
            directorWidgetTip(controls.editor_seed, "Seed for Generate #2. For Ollama Options, enable use_seed. Open the Shot gate to recompose; the Core gate may remain ON.");
            directorWidgetTip(controls.freeze, "ON: reuse captured Pass #1 analysis and context. OFF: also opens connected Shot Editor gates for fresh analysis and composition.");
            controls.status=addCoreReadout(host,"Director Status","IDLE");
            controls.passOne=addCoreReadout(host,"Pass #1 Direction","No analysis captured · run DIRECT");
            addActionButton(host,"View Pass #1 Direction",()=>{syncDirectorCore();const src=corePassOneSources(host);viewPassOneDirection(src.snapshot,src.editor);});
            addActionButton(host,"View Status",()=>{
                syncDirectorCore();
                viewSavedGen2Trace(host,null,"Director Status",buildCoreStatusReport(host));
            });
            addActionButton(host,"Reset Director Context",requestDirectorContextReset,"#602928");
            compactActions(host,"director_core_actions",[["View Pass #1 Direction","direction","neutral"],["View Status","status","neutral"]]);
            compactActions(host,"director_core_reset",[["Reset Director Context","reset director context","danger",true]],null,true);
            host.setDirtyCanvas?.(true,true);
        }
        attachCoreSnapshotRestore(host,snapshot,editor);
        syncCoreSnapshotBinding(host,snapshot,editor);
        const c=host.__directorCoreControls;
        updateReadout(host,c.analysis_seed,widgetOf(coreSeedTarget(host,generators[0]),"seed")?.value);
        updateReadout(host,c.editor_seed,widgetOf(coreSeedTarget(host,generators[1]),"seed")?.value);
        updateReadout(host,c.freeze,!!widgetOf(snapshot,"materialized")?.value);
        for (const e of editors) {
            const reset=widgetOf(e,"Reset Director Context (clear saved state)");
            if (reset && !reset.__directorCoreHidden) {
                hideDirectorWidget(reset); reset.__directorCoreHidden=true;
                e.onResize?.(e.size); e.setDirtyCanvas?.(true,true);
            }
        }
        if (editor) {
            if (editor.__directorValidationFresh && snapshot) {
                const fingerprint=coreFingerprint(host,snapshot,editor);
                if (host.__directorObservedEditor !== editor || host.__directorObservedRevision !== editor.__directorCaptureRevision || !host.__directorFingerprint) {
                    host.__directorFingerprint=fingerprint;host.__directorObservedRevision=editor.__directorCaptureRevision;host.__directorObservedEditor=editor;
                } else if (host.__directorFingerprint!==fingerprint) editor.__directorValidationFresh=false;
            } else host.__directorFingerprint=null;
        }
        const text=coreStatus(host,snapshot,editor,compatible,configurationIssue);
        updateReadout(host,c.status,text);
        const direction=passOneDirection(snapshot,editor);
        updateReadout(host,c.passOne,passOnePreview(direction));
        if (status) {
            updatePassOneReadout(status,direction);
            updateReadout(status,widgetOf(status,"Status"),text);
            status.__directorReport=String(widgetOf(editor,"shot_validation")?.value ?? "");
        }
    }
}

// The portable Bundle Prepare reads references through virtual Get/Set and
// OBVPM Bundle constants. Those links do not appear in directorReachable.
// Compare graph-visible source controls, not image pixels or saved shot data.
const referenceInputIds=new WeakMap();
let nextReferenceInputId=0;
function referenceInputId(node){
    if(!referenceInputIds.has(node))referenceInputIds.set(node,++nextReferenceInputId);
    return referenceInputIds.get(node);
}
function directorReferenceInputSignature(prepare) {
    const entries=allDirectorGraphNodes(), byNode=new Map(entries.map(e=>[e.node,e]));
    const root=byNode.get(prepare);
    if(!root)return null;
    const seen=new Set(), pending=[prepare,...directorReachable(prepare,true)], rows=[];
    function addProducer(n){
        if(seen.has(n))return;
        pending.push(n,...directorReachable(n,true).filter(x=>!seen.has(x)));
    }
    const is=(n,t)=>n.type===t||n.comfyClass===t;
    while(pending.length){
        const n=pending.shift();if(!n||seen.has(n))continue;seen.add(n);
        const entry=byNode.get(n);if(!entry)continue;
        if(n!==prepare){
            // Do not track display-only selection/preview controls, and do
            // not include any downstream analysis, prompts or job state.
            const controls=primitiveControls(n).filter(([k])=>!['selected','vrp_preview','preview'].includes(k));
            rows.push([referenceInputId(n),String(n.id),n.type,n.mode??null,
                (n.inputs??[]).map(i=>[i.name,i.link??null]),controls]);
        }else rows.push(['prepare',(n.inputs??[]).map(i=>[i.name,i.link??null])]);
        // Ordinary wires/subgraph boundaries are already traversed above.
        // Only expand additional virtual producers in the same graph.
        const get=is(n,'GetNode')?widgetOf(n,'Constant')?.value:
            (isObvpmClass(n,'Unbundle')?widgetOf(n,'get')?.value:null);
        if(typeof get==='string'&&get.trim()){
            for(const e of entries){
                if(e.graph!==entry.graph||seen.has(e.node))continue;
                const producer=e.node;
                const set=is(producer,'SetNode')?widgetOf(producer,'Constant')?.value:
                    (isObvpmClass(producer,'Bundle')||isObvpmClass(producer,'OverrideBundleValues')?widgetOf(producer,'set')?.value:null);
                if(set===get)addProducer(producer);
            }
        }
        // A virtual override can itself read another named bundle.
        if(isObvpmClass(n,'OverrideBundleValues')){
            const key=widgetOf(n,'get')?.value;
            if(typeof key==='string'&&key.trim())for(const e of entries){
                if(e.graph!==entry.graph||seen.has(e.node))continue;
                if((isObvpmClass(e.node,'Bundle')||isObvpmClass(e.node,'OverrideBundleValues'))&&widgetOf(e.node,'set')?.value===key)addProducer(e.node);
            }
        }
    }
    // Stable ordering, independent of walk order. No graph writes.
    return JSON.stringify(rows.sort((a,b)=>String(a[0]).localeCompare(String(b[0]))));
}
function attachSavedShotSources(node) {
    if(!node.__directorSavedShotSources && [node.comfyClass,node.type].some(t=>["H3DirectorContextPrepare","H3DirectorContextPrepareBundle"].includes(t)))
        node.__directorSavedShotSources=()=>directorReachable(node,false).filter(isShotStateNode);
    if(!node.__directorReferenceInputSignature && [node.comfyClass,node.type].includes('H3DirectorContextPrepareBundle'))
        node.__directorReferenceInputSignature=()=>directorReferenceInputSignature(node);
}
app.registerExtension({
    name: "obvpm-director.shot-state",
    nodeCreated(node) {
        attachSavedShotSources(node);
        labelDirectorTimelineSocket(node);
        if ((((node.type === "H3DirectorContextRequestBuilder" || node.type === "H3DirectorContextRequestBuilderVanilla") || node.type === "H3DirectorContextRequestBuilderBundle") || ((node.comfyClass === "H3DirectorContextRequestBuilder" || node.comfyClass === "H3DirectorContextRequestBuilderVanilla") || node.comfyClass === "H3DirectorContextRequestBuilderBundle")) && node.addWidget && node.widgets?.some(w=>w.name === "direction")) attachReferenceStatus(node);
    },
    loadedGraphNode(node) {
        attachSavedShotSources(node);
        labelDirectorTimelineSocket(node);
        if ((((node.type === "H3DirectorContextRequestBuilder" || node.type === "H3DirectorContextRequestBuilderVanilla") || node.type === "H3DirectorContextRequestBuilderBundle") || ((node.comfyClass === "H3DirectorContextRequestBuilder" || node.comfyClass === "H3DirectorContextRequestBuilderVanilla") || node.comfyClass === "H3DirectorContextRequestBuilderBundle")) && node.addWidget && node.widgets?.some(w=>w.name === "direction")) attachReferenceStatus(node);
    },

    setup() {
        // Frontend-only UI observer. Job reconciliation polls separately,
        // only while Director-owned prompt IDs remain unresolved.
        setInterval(() => {
            watchTimelineNext();
            watchRecipeReservations();
            watchRootAdvancement();
            for (const {node} of allDirectorGraphNodes()) if (isShotStateNode(node)) {syncApplyButton(node);syncExecutionPlan(node);}
            for (const {node} of allDirectorGraphNodes()) {
                attachSavedShotSources(node);
                try { node.__directorCheckReferenceInputs?.(); }
                catch(error) { console.warn('[OBVPM Director] Reference UI update failed',error); }
            }
            try { syncDirectorCore(); } catch (error) { console.warn("[OBVPM Director] Core UI update failed",error); }
        }, 250);
    },

    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name === "H3DirectorStatus") {
            const created=nodeType.prototype.onNodeCreated;
            nodeType.prototype.onNodeCreated=function(){
                const result=created?.apply(this,arguments);
                const w=this.addWidget("text","Status","IDLE · awaiting validation",null,{serialize:false,readOnly:true});if(w) w.disabled=true;
                addActionButton(this,"View validation report",()=>viewSavedGen2Trace(this,null,"Director validation",this.__directorReport??""));
                attachPassOneReadout(this);
                addActionButton(this,"View Pass #1 Direction",()=>{
                    const host=allDirectorGraphNodes().find(e=>e.node===this)?.host;
                    if (host && isCore(host)) { const src=corePassOneSources(host); viewPassOneDirection(src.snapshot,src.editor); }
                    else recipeNotice("Pass #1 Direction is available inside a connected Director Core.");
                });
                return result;
            };
            const executed=nodeType.prototype.onExecuted;
            nodeType.prototype.onExecuted=function(message){
                executed?.apply(this,arguments);
                const report=message?.director_status?.[0];
                if(typeof report==="string") { this.__directorReport=report; updateReadout(this,widgetOf(this,"Status"),report.split("\n").find(l=>/^(PASS|FAIL|WARNING)/.test(l))??"Validation received"); }
            };
        }
        if ((nodeData.name === "H3DirectorRequestBuilder" || ((nodeData.name === "H3DirectorContextRequestBuilder" || nodeData.name === "H3DirectorContextRequestBuilderVanilla") || nodeData.name === "H3DirectorContextRequestBuilderBundle"))) {
            const created = nodeType.prototype.onNodeCreated;
            nodeType.prototype.onNodeCreated = function() {
                const result = created?.apply(this, arguments);
                attachReferenceStatus(this);
                for (const key of ["direction", "reference_roles"]) {
                    const widget = this.widgets?.find(w => w.name === key);
                    if (!widget || widget.__directorReferenceWatch) continue;
                    const previous = widget.callback;
                    widget.callback = (...args) => {
                        const r = previous?.apply(widget, args);
                        updateReferenceStatus(this, "○ Reference roles: input changed — turn Pass #1 OFF to refresh");
                        return r;
                    };
                    widget.__directorReferenceWatch = true;
                }
                return result;
            };
        }
        if (nodeData.name === "H3DirectorAnalysisCompose") {
            const created = nodeType.prototype.onNodeCreated;
            nodeType.prototype.onNodeCreated = function() {
                const result = created?.apply(this, arguments);
                attachReferenceStatus(this);
                return result;
            };
            const executed = nodeType.prototype.onExecuted;
            nodeType.prototype.onExecuted = function(message) {
                executed?.apply(this, arguments);
                try {
                    const raw = message?.director_reference_status?.[0]
                        ?? message?.director_reference_status;
                    if (!raw) return;
                    const state = typeof raw === "string" ? JSON.parse(raw) : raw;
                    const summary = state?.summary ?? "○ Reference roles: unresolved";
                    updateReferenceStatus(this, summary);
                    for (const builder of upstreamRequestBuilders(this)) {
                        updateReferenceStatus(builder, summary);
                    }
                } catch (error) {
                    console.warn("[OBVPM Director] reference status update failed", error);
                }
            };
        }
        if (nodeData.name === "H3DirectorContextReset") {
            const originalCreated = nodeType.prototype.onNodeCreated;
            nodeType.prototype.onNodeCreated = function() {
                const result = originalCreated?.apply(this, arguments);
                addActionButton(this, "Reset Director Context (this workflow)",
                    requestDirectorContextReset);
                return result;
            };
        }
        if (nodeData.name === "H3DirectorAnalysisSnapshot") {
            const originalSerialize = nodeType.prototype.onSerialize;
            nodeType.prototype.onSerialize = function(data) {
                const result = originalSerialize?.apply(this,arguments);
                writeSnapshotSerialization(this,data);
                return result;
            };
            const originalConfigure = nodeType.prototype.onConfigure;
            nodeType.prototype.onConfigure = function(data) {
                const result = originalConfigure?.apply(this,arguments);
                restoreSnapshotSerialization(this,data);
                return result;
            };
            const originalCreated = nodeType.prototype.onNodeCreated;
            nodeType.prototype.onNodeCreated = function() {
                const result = originalCreated?.apply(this, arguments);
                addActionButton(this, "Reset Director Context (clear saved state)", requestDirectorContextReset, "#873636");
                return result;
            };
            const originalExecuted = nodeType.prototype.onExecuted;
            nodeType.prototype.onExecuted = function(message) {
                originalExecuted?.apply(this, arguments);
                try {
                    const raw = message?.director_analysis_snapshot?.[0]
                        ?? message?.director_analysis_snapshot;
                    if (!raw) return;
                    const state = typeof raw === "string" ? JSON.parse(raw) : raw;
                    directorApplySnapshotCapture(this,state);
                } catch (e) {
                    console.warn("[OBVPM Director] could not materialize analysis snapshot", e);
                }
            };
        }
        if (nodeData.name === "H3DirectorShotState") {
            const originalCreated = nodeType.prototype.onNodeCreated;
            nodeType.prototype.onNodeCreated = function() {
                const result = originalCreated?.apply(this, arguments);
                applyShotStateWidgetLayout(this);
                addActionButton(this, "▶ DIRECT", () => executeDirectorOnly(this), "#21593a");
                putWidgetAfter(this, "▶ DIRECT", "materialized");
                attachAutoApprove(this);
                addActionButton(this, "Apply approved prompt to Recipe", () => {
                    applyApprovedPrompt(this);
                });
                addActionButton(this, "View saved Gen #2 Thinking", () =>
                    viewSavedGen2Trace(this, "shot_gen2_thinking", "Generate #2 Thinking"));
                addActionButton(this, "View saved Gen #2 Raw JSON", () =>
                    viewSavedGen2Trace(this, "shot_gen2_raw_json", "Generate #2 Raw JSON"));
                addActionButton(this, "View / Copy Director Debug Report", () =>
                    viewSavedGen2Trace(this, null, "Director Debug Report",
                        buildDirectorDebugReport(this)));
                applyShotStateWidgetLayout(this);
                const actions=compactActions(this,"director_shot_actions",[["▶ DIRECT","DIRECT","primary"],["Apply approved prompt to Recipe","APPLY","accept"]],"auto_approve");
                if(actions?.buttons)this.__directorApplyDOM=actions.buttons[1];
                syncApplyButton(this);
                return result;
            };

            const originalConfigured = nodeType.prototype.onConfigure;
            nodeType.prototype.onConfigure = function() {
                const result = originalConfigured?.apply(this, arguments);
                applyShotStateWidgetLayout(this);
                attachAutoApprove(this);
                syncAutoApprove(this);
                syncApplyButton(this);
                return result;
            };

            const originalExecuted = nodeType.prototype.onExecuted;
            nodeType.prototype.onExecuted = function(message) {
                if (originalExecuted) originalExecuted.apply(this, arguments);
                try {
                    const raw = message?.director_shot_state?.[0] ?? message?.director_shot_state;
                    if (!raw) return;
                    const state = typeof raw === "string" ? JSON.parse(raw) : raw;
                    directorApplyShotCapture(this,state);
                } catch (e) {
                    console.warn("[OBVPM Director] could not materialize shot state widgets", e);
                }
            };
        }
    },
});
