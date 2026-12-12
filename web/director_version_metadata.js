import { app } from "../../scripts/app.js";

// ComfyUI workflow/clipboard validation requires SemVer, not normalized PEP 440.
// Migrate only our own local development metadata; never touch a node's state,
// links, widgets, foreign nodepacks or valid version strings.
const directorNodeTypes = new Set([
    "H3DirectorStatus", "H3DirectorFlavour", "H3DirectorRequestBuilder",
    "H3DirectorVRAMHandoff", "H3DirectorVRAMCleanup", "H3DirectorAnalysisSnapshot", "H3DirectorContextReset",
    "H3DirectorAnalysisCompose", "H3DirectorResponseValidator", "H3DirectorShotState",
    "H3DirectorRecipePrompt", "H3DirectorOpenAIGenerate",
    "H3DirectorContextRequestBuilder", "H3DirectorContextRequestBuilderVanilla",
    "H3DirectorContextRequestBuilderBundle", "H3DirectorContextPrepare",
    "H3DirectorContextPrepareBundle", "H3DirectorVisionBudget", "H3DirectorCharacterContext", "H3DirectorRefModContext"
]);
function normalizeDirectorVersion(node) {
    if (!node || ![node.comfyClass, node.type].some(t => directorNodeTypes.has(t))) return;
    const p = node.properties;
    if (!p || (p.cnr_id && p.cnr_id !== "h3-obvpm-director")) return;
    const match = /^0\.6\.4\.dev(11|12|13|14|15|16)$/.exec(p.ver);
    if (match) p.ver = `0.6.4-dev.${match[1]}`;
    else if (typeof p.ver === "string") {
        const dev = /^(0\.7\.1)\.dev(0|[1-9]\d*)$/.exec(p.ver);
        if (dev) p.ver = `${dev[1]}-dev.${dev[2]}`;
    }
}
function normalizeDirectorGraph(graph, seen = new Set()) {
    if (!graph || seen.has(graph)) return;
    seen.add(graph);
    for (const node of graph._nodes ?? graph.nodes ?? []) {
        normalizeDirectorVersion(node);
        if (node.subgraph) normalizeDirectorGraph(node.subgraph, seen);
    }
}
app.registerExtension({
    name: "obvpm-director.version-metadata",
    nodeCreated(node) { normalizeDirectorVersion(node); },
    loadedGraphNode(node) { normalizeDirectorVersion(node); },
    afterConfigureGraph() { normalizeDirectorGraph(app.graph); }
});
