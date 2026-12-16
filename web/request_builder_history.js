// H3-DIRECTOR-CONTEXT-DEV10
// H3-DIRECTOR-CONTEXT-DEV09
// H3-DIRECTOR-CONTEXT-DEV07
import { app } from "../../scripts/app.js";
import { directorUI } from "./director_ui.js";

// History belongs to its Request Builder inside the ComfyUI workflow JSON.
// No browser-wide storage, timeline/Recipe synchronization, or backend storage.
// Only direction + reference_roles are retained, never image or model data.
const HISTORY_PROPERTY = "director_request_history_v1";
const HISTORY_LIMIT = 100;
const HISTORY_ROW_HEIGHT = 20; // standard one-line ComfyUI control height

function bundleDirectionOnly(node) {
    return [node?.type, node?.comfyClass].some(t => t === "H3DirectorContextRequestBuilderBundle" || t === "H3DirectorContextRequestBuilderVanilla");
}
function equalLivePair(node, a, b) {
    return bundleDirectionOnly(node) ? !!a && !!b && a.direction === b.direction : equalPair(a,b);
}

function widgetsPair(node) {
    const widget = name => node.widgets?.find(w => w.name === name)?.value;
    return {
        direction: String(widget("direction") ?? ""),
        reference_roles: String(widget("reference_roles") ?? ""),
    };
}

function validPair(item) {
    return item && typeof item === "object" &&
        typeof item.direction === "string" && typeof item.reference_roles === "string";
}

function equalPair(a, b) {
    return !!a && !!b && a.direction === b.direction && a.reference_roles === b.reference_roles;
}

function readEntries(node) {
    const raw = node.properties?.[HISTORY_PROPERTY];
    if (!Array.isArray(raw)) return [];
    return raw.filter(validPair).slice(-HISTORY_LIMIT).map(x => ({
        direction: x.direction, reference_roles: x.reference_roles,
    }));
}

function writeEntries(node, entries) {
    node.properties ??= {};
    // Keep a plain JSON-compatible copy so ComfyUI serializes it with this
    // Request Builder. Nothing is written to localStorage or to OBVPM shot data.
    node.properties[HISTORY_PROPERTY] = entries.slice(-HISTORY_LIMIT).map(x => ({
        direction: x.direction, reference_roles: x.reference_roles,
    }));
    app.graph?.change?.();
    return true;
}

function status(node, message = "") {
    const w = node.widgets?.find(x => x.name === "director_history_status");
    if (!w) return;
    const entries = readEntries(node);
    const state = node.__directorHistory;
    const current = widgetsPair(node);
    const selected = state?.cursor >= 0 ? entries[state.cursor] : null;
    const label = selected
        ? `${state.cursor + 1}/${entries.length}${equalLivePair(node, current, selected) ? "" : " · edited"}`
        : `draft · ${entries.length} saved`;
    w.value = `History: ${message || label}`;
    node.setDirtyCanvas?.(true, true);
    app.graph?.setDirtyCanvas?.(true, true);
}

function notice(node, message) {
    status(node, message);
    console.info(`[OBVPM Director] ${message}`);
}

function applyPair(node, pair) {
    if (!validPair(pair)) return;
    const state = node.__directorHistory;
    state.applying = true;
    try {
        for (const key of ["direction", "reference_roles"]) {
            const w = node.widgets?.find(x => x.name === key);
            if (!w) continue;
            w.value = pair[key];
            w.callback?.(w.value, app.canvas, node, w);
        }
    } finally {
        state.applying = false;
    }
    node.setDirtyCanvas?.(true, true);
    app.graph?.setDirtyCanvas?.(true, true);
    app.graph?.change?.();
}

function rememberDraft(node, entries) {
    const state = node.__directorHistory;
    const now = widgetsPair(node);
    if (state.cursor < 0 || !equalLivePair(node, now, entries[state.cursor])) {
        state.draft = now;
    }
}

function showIndex(node, entries, index) {
    const state = node.__directorHistory;
    if (index < 0 || index >= entries.length) {
        state.cursor = -1;
        applyPair(node, state.draft ?? widgetsPair(node));
    } else {
        state.cursor = index;
        applyPair(node, entries[index]);
    }
    status(node);
}

function previous(node) {
    const entries = readEntries(node);
    if (!entries.length) return notice(node, "no saved entries");
    rememberDraft(node, entries);
    const cursor = node.__directorHistory.cursor;
    showIndex(node, entries, cursor < 0 ? entries.length - 1 : Math.max(0, cursor - 1));
}

function next(node) {
    const entries = readEntries(node);
    if (!entries.length) return notice(node, "no saved entries");
    const cursor = node.__directorHistory.cursor;
    if (cursor < 0) return notice(node, "already on draft");
    rememberDraft(node, entries);
    showIndex(node, entries, cursor + 1);
}

function recordPair(pair, node, source) {
    if (!validPair(pair) || (!pair.direction.trim() && !pair.reference_roles.trim())) {
        notice(node, "empty direction/roles not saved");
        return false;
    }
    const entries = readEntries(node);
    // Repeated seed runs do not flood the list. An edited old entry becomes
    // a new pair; repeating an existing one promotes it to the newest slot.
    const prior = entries.findIndex(entry => equalPair(entry, pair));
    if (prior >= 0) entries.splice(prior, 1);
    entries.push(pair);
    writeEntries(node, entries);
    const state = node.__directorHistory;
    if (equalLivePair(node, widgetsPair(node), pair)) {
        state.cursor = entries.length - 1;
        state.draft = pair;
    } else {
        // The queued run may complete after the user has edited the form.
        // Store the executed inputs without replacing their live draft.
        state.cursor = -1;
        state.draft = widgetsPair(node);
    }
    status(node);
    if (source === "execution") {
        console.info("[OBVPM Director] executed Request Builder pair recorded in workflow");
    }
    return true;
}

function save(node) {
    recordPair(widgetsPair(node), node, "manual");
}

function removeSelected(node) {
    const entries = readEntries(node);
    const state = node.__directorHistory;
    const index = state.cursor;
    if (index < 0 || index >= entries.length) {
        return notice(node, "select a saved entry before Delete");
    }
    if (!equalLivePair(node, widgetsPair(node), entries[index])) {
        return notice(node, "unsaved edits: Save or navigate before Delete");
    }
    if (typeof window !== "undefined" && typeof window.confirm === "function" &&
        !window.confirm(`Delete saved Director direction/roles ${index + 1}/${entries.length}?`)) return;
    entries.splice(index, 1);
    writeEntries(node, entries);
    if (entries.length) showIndex(node, entries, Math.min(index, entries.length - 1));
    else showIndex(node, entries, -1);
}

const HISTORY_TIPS = {
    "Previous ◀": "Load the previous saved direction.", "◀ Previous": "Load the previous saved direction.",
    "Next ▶": "Load the next saved direction.",
    "Save": "Save the current direction to this node's history.",
    "Delete": "Remove the selected history entry.",
    "Export History": "Export this node's direction history to JSON.",
    "Import History": "Import direction history from JSON."
};
function addHistoryButton(node, name, handler) {
    if (node.widgets?.some(w => w.name === name)) return;
    const w = node.addWidget("button", name, null, () => handler(node), {serialize: false});
    if (w) { const tip=HISTORY_TIPS[name.replace(/^History · /, "")]; if(tip) w.tooltip=tip; w.options = {...(w.options || {}), serialize: false, ...(tip?{tooltip:tip}:{})}; }
}

// Compact history toolbar, with Delete deliberately separated.
// Older frontends without addDOMWidget retain native action buttons.
function addHistoryRow(node, name, actions, right=false) {
    if (typeof node.addDOMWidget !== "function" || typeof document === "undefined") return false;
    if(typeof directorUI!=="undefined") {
        return !!directorUI.toolbar(node,name,actions.map(([label,handler])=>directorUI.button(label,()=>handler(node),label==="Delete"?"danger":"neutral",HISTORY_TIPS[label],label==="Delete")),{right});
    }
    const row = document.createElement("div");
    const h = HISTORY_ROW_HEIGHT;
    // Constrain both the graph layout and the actual HTML element. A CSS grid
    // with stretch alignment alone can expand to fill the DOM overlay's slot.
    row.style.cssText = `display:grid;grid-template-columns:repeat(${actions.length},minmax(0,1fr));grid-template-rows:${h}px;gap:4px;width:100%;height:${h}px!important;min-height:${h}px!important;max-height:${h}px!important;flex:0 0 ${h}px;box-sizing:border-box;padding:0 10px;align-items:center;align-content:start;overflow:hidden;--comfy-widget-height:${h}px;--comfy-widget-min-height:${h}px;--comfy-widget-max-height:${h}px;`;
    for (const [label, handler] of actions) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = label;
        if (HISTORY_TIPS[label]) button.title = HISTORY_TIPS[label];
        button.style.cssText = `min-width:0;height:${h}px;min-height:0;max-height:${h}px;box-sizing:border-box;padding:0 3px;border:0;border-radius:4px;background:var(--comfy-input-bg,#343434);color:var(--input-text,#ddd);font:12px sans-serif;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;`;
        button.addEventListener("pointerdown", event => event.stopPropagation());
        button.addEventListener("click", event => { event.stopPropagation(); handler(node); });
        row.append(button);
    }
    const widget = node.addDOMWidget(name,"custom",row,{
        serialize:false,hideOnZoom:false,margin:0,
        getMinHeight:()=>h,getMaxHeight:()=>h,getHeight:()=>h,
    });
    if (!widget) return false;
    widget.serialize = false;
    // Preserve the DOM widget's options object rather than replacing it.
    if (widget.options) widget.options.serialize = false;
    return true;
}

// History stays scoped to the node; explicit transfer when replacing a builder.
const HISTORY_TYPES = new Set(["H3DirectorRequestBuilder", "H3DirectorContextRequestBuilderVanilla", "H3DirectorContextRequestBuilder", "H3DirectorContextRequestBuilderBundle"]);
function historyCandidates(data) {
    if (data?.schema === "obvpm-director-history-v1" && Array.isArray(data.entries)) {
        return [{label:"Director history export",entries:data.entries.filter(validPair)}];
    }
    const candidates=[];
    function visit(graph, path, depth=0) {
        if (!graph || typeof graph!=="object" || depth>16) return;
        for (const n of Array.isArray(graph.nodes)?graph.nodes:[]) {
            if (!HISTORY_TYPES.has(n.type) || !Array.isArray(n.properties?.[HISTORY_PROPERTY])) continue;
            const entries=n.properties[HISTORY_PROPERTY].filter(validPair);
            if(entries.length)candidates.push({label:`${path} / ${n.title||n.type} #${n.id??"?"}`,entries});
        }
        for (const sg of Array.isArray(graph.definitions?.subgraphs)?graph.definitions.subgraphs:[]) visit(sg,`${path} / ${sg.name||"Subgraph"}`,depth+1);
    }
    visit(data?.workflow||data,"Workflow");
    return candidates;
}
function mergeHistory(node, imported) {
    const merged=[];
    // Preserve current history's recency, append only distinct existing pairs.
    for (const pair of [...imported.filter(validPair).slice(-HISTORY_LIMIT),...readEntries(node)]) {
        const i=merged.findIndex(e=>equalPair(e,pair));if(i>=0)merged.splice(i,1);
        merged.push({direction:pair.direction,reference_roles:pair.reference_roles});
    }
    const count=merged.length;
    const truncated=count>HISTORY_LIMIT || imported.length>HISTORY_LIMIT;
    writeEntries(node,merged);
    node.__directorHistory.cursor=-1;
    node.__directorHistory.draft=widgetsPair(node);
    notice(node,`merged ${Math.min(count,HISTORY_LIMIT)} saved${truncated?` (limit ${HISTORY_LIMIT})`:""}`);
}
function exportHistory(node) {
    const entries=readEntries(node);
    if(!entries.length)return notice(node,"no saved entries");
    const blob=new Blob([JSON.stringify({schema:"obvpm-director-history-v1",entries},null,2)],{type:"application/json"});
    const url=URL.createObjectURL(blob);
    const a=document.createElement("a");a.href=url;a.download=`director-history-${node.id??"builder"}.json`;
    document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
    notice(node,`exported ${entries.length} saved`);
}
function importHistory(node) {
    const input=document.createElement("input");input.type="file";input.accept=".json,application/json";
    input.onchange=async()=>{
        try {
            const file=input.files?.[0];if(!file)return;
            const candidates=historyCandidates(JSON.parse(await file.text())).filter(c=>c.entries.length);
            if(!candidates.length)return notice(node,"no saved Director history in file");
            let index=0;
            if(candidates.length>1){
                const selected=window.prompt("Select the Request Builder history to import:\n"+candidates.map((c,i)=>`${i+1}: ${c.label} (${c.entries.length} entries)`).join("\n"),"1");
                if(selected===null)return;
                index=Number(selected)-1;
                if(!Number.isInteger(index)||index<0||index>=candidates.length)return notice(node,"invalid history selection");
            }
            mergeHistory(node,candidates[index].entries);
        } catch(e){notice(node,"history import failed: "+String(e));}
    };
    input.click();
}

function attachHistory(node) {
    if (node.__directorHistory || !node.addWidget || !node.widgets?.some(w=>w.name === "direction") || (!bundleDirectionOnly(node) && !node.widgets?.some(w=>w.name === "reference_roles"))) return;
    node.__directorHistory = {cursor: -1, draft: widgetsPair(node), applying: false};
    if (!addHistoryRow(node,"director_history_actions",[["◀ Previous",previous],["Next ▶",next],["Save",save],["Export History",exportHistory],["Import History",importHistory]])) {
        addHistoryButton(node, "History · ◀ Previous", previous);
        addHistoryButton(node, "History · Next ▶", next);
        addHistoryButton(node, "History · Save", save);
        addHistoryButton(node, "Export History", exportHistory);
        addHistoryButton(node, "Import History", importHistory);
    }
    if (!addHistoryRow(node,"director_history_delete",[["Delete",removeSelected]],true)) {
        addHistoryButton(node, "History · Delete", removeSelected);
    }
    if (["H3DirectorContextRequestBuilder", "H3DirectorContextRequestBuilderBundle"].includes(node.comfyClass) || ["H3DirectorContextRequestBuilder", "H3DirectorContextRequestBuilderBundle"].includes(node.type)) {
        const duration = node.addWidget("text", "director_effective_duration", "Duration: execute node", null, {serialize:false,readOnly:true});
        if (duration) { duration.disabled=true;duration.options={...duration.options,serialize:false,readOnly:true}; }
    }
    const label = node.addWidget("text", "director_history_status", "", null,
        {serialize: false, readOnly: true});
    if (label) {
        label.options = {...(label.options || {}), serialize: false, readOnly: true};
        label.disabled = true;
    }
    status(node);
}

app.registerExtension({
    name: "obvpm-director.request-builder-history",
    // Ensure the new builder attaches even when the native node-created hook runs
    // before its widgets exist, or a frontend restores a node from workflow JSON.
    nodeCreated(node) {
        if (((node.comfyClass === "H3DirectorContextRequestBuilder" || node.comfyClass === "H3DirectorContextRequestBuilderVanilla") || node.comfyClass === "H3DirectorContextRequestBuilderBundle") || ((node.type === "H3DirectorContextRequestBuilder" || node.type === "H3DirectorContextRequestBuilderVanilla") || node.type === "H3DirectorContextRequestBuilderBundle")) attachHistory(node);
    },
    loadedGraphNode(node) {
        if (((node.comfyClass === "H3DirectorContextRequestBuilder" || node.comfyClass === "H3DirectorContextRequestBuilderVanilla") || node.comfyClass === "H3DirectorContextRequestBuilderBundle") || ((node.type === "H3DirectorContextRequestBuilder" || node.type === "H3DirectorContextRequestBuilderVanilla") || node.type === "H3DirectorContextRequestBuilderBundle")) { attachHistory(node); status(node); }
    },
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "H3DirectorRequestBuilder" && (nodeData.name !== "H3DirectorContextRequestBuilder" && nodeData.name !== "H3DirectorContextRequestBuilderVanilla" && nodeData.name !== "H3DirectorContextRequestBuilderBundle")) return;
        const created = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function() {
            const result = created?.apply(this, arguments);
            attachHistory(this);
            return result;
        };
        const serialized = nodeType.prototype.onSerialize;
        nodeType.prototype.onSerialize = function(info) {
            const saved = Array.isArray(this.properties?.[HISTORY_PROPERTY]) ? readEntries(this) : null;
            const result = serialized?.apply(this, arguments);
            if (info && saved !== null) {
                info.properties ??= {};
                info.properties[HISTORY_PROPERTY] = saved;
            }
            return result;
        };
        const configured = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function(info) {
            const saved = Array.isArray(info?.properties?.[HISTORY_PROPERTY]) ? info.properties[HISTORY_PROPERTY].filter(validPair).slice(-HISTORY_LIMIT).map(x=>({...x})) : null;
            const result = configured?.apply(this, arguments);
            // Restore the exact serialized property after frontend configuration.
            // Do not infer identity or merge histories from unrelated nodes.
            if (saved !== null) {
                this.properties ??= {};
                this.properties[HISTORY_PROPERTY] = saved;
            }
            attachHistory(this);
            // onConfigure is called once the saved node properties have been
            // restored. Never replace the workflow's current Direction/roles.
            if (this.__directorHistory) {
                this.__directorHistory.cursor = -1;
                this.__directorHistory.draft = widgetsPair(this);
                status(this);
            }
            return result;
        };
        const executed = nodeType.prototype.onExecuted;
        nodeType.prototype.onExecuted = function(message) {
            executed?.apply(this, arguments);
            if (!this.__directorHistory) attachHistory(this);
            if (!this.__directorHistory) return;
            let duration=this.widgets?.find(w=>w.name==="director_effective_duration");
            if (!duration && nodeData.name!=="H3DirectorRequestBuilder" && nodeData.name!=="H3DirectorContextRequestBuilderVanilla" && this.addWidget) {
                duration=this.addWidget("text", "director_effective_duration", "Duration: execute node", null, {serialize:false,readOnly:true});
                if(duration){duration.disabled=true;duration.options={...duration.options,serialize:false,readOnly:true};}
            }
            const effective=message?.director_effective_duration;
            if (duration) duration.value=effective?`Duration (last executed): ${Array.isArray(effective)?effective[0]:effective}`:"Duration: execute node";
            const raw = message?.director_request_history?.[0] ?? message?.director_request_history;
            if (!raw) return;
            try {
                const pair = typeof raw === "string" ? JSON.parse(raw) : raw;
                recordPair(pair, this, "execution");
            } catch (error) {
                console.warn("[OBVPM Director] invalid executed history payload", error);
            }
        };
    },
});
