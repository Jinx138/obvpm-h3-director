const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.join(__dirname, '..');
const workspace = require('../examples/H3-Director-Portable-OBVPM-OpenAI.json');
const core = workspace.definitions.subgraphs[0];
const host = workspace.nodes.find(node => node.type === core.id);
host.subgraph = core;
for (const graph of [workspace, core]) {
    graph.links = new Map(graph.links.map(link => [link.id ?? link[0], link]));
    for (const node of graph.nodes) {
        node.widgets = Object.entries(node.widgets_values_named ?? {}).map(([name, value]) => ({name, value}));
    }
}
const editor = workspace.nodes.find(node => node.type === 'H3DirectorShotState');
const app = {graph: workspace, registerExtension() {}};
const context = vm.createContext({app, host, editor});
const source = fs.readFileSync(path.join(root, 'web/director_state.js'), 'utf8');
vm.runInContext(source.replace(/^import .*;$/gm, ''), context);
const run = code => vm.runInContext(code, context);
const {snapshot, generators} = run('coreDiagnostics(host)');
assert.equal(generators.length, 2);
assert.equal(run('coreDiagnostics(host).compatible'), false);
for (const generator of generators) {
    const model = generator.inputs.find(input => input.name === 'model');
    if (model) model.link = 100;
    else generator.inputs.push({name: 'model', link: 100});
}
assert.equal(run('coreDiagnostics(host).compatible'), true);
assert.equal(run('gatePlan(editor)'), 'Analyze + Compose');
snapshot.widgets.find(w => w.name === 'materialized').value = true;
assert.equal(run('gatePlan(editor)'), 'Recompose');
editor.widgets.find(w => w.name === 'materialized').value = true;
assert.equal(run('gatePlan(editor)'), 'Frozen · no execution');
editor.properties.director_auto_approve_v1 = true;
assert.equal(run('gatePlan(editor)'), 'Generate with Recipe');
