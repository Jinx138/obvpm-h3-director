import json, unittest, pathlib, importlib.util, sys, re
from fixture_flavour import NEUTRAL_FLAVOUR
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('release_rc1', ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
pkg=importlib.util.module_from_spec(spec);sys.modules[spec.name]=pkg;spec.loader.exec_module(pkg)
from release_rc1.nodes import H3DirectorContextRequestBuilderVanilla, H3DirectorContextRequestBuilder, H3DirectorContextRequestBuilderBundle
from release_rc1.context_prepare import build_context
class Release(unittest.TestCase):
 def test_node_registration(self):
  self.assertEqual(len(pkg.NODE_CLASS_MAPPINGS),20)
  self.assertEqual(set(pkg.NODE_CLASS_MAPPINGS),set(pkg.NODE_DISPLAY_NAME_MAPPINGS))
  for key in ('H3DirectorContextPrepare','H3DirectorContextPrepareBundle','H3DirectorContextRequestBuilderVanilla','H3DirectorContextRequestBuilder','H3DirectorRefModContext','H3DirectorCharacterContext'):
   self.assertIn(key,pkg.NODE_CLASS_MAPPINGS)
 def test_compact_equivalence(self):
  cls=H3DirectorContextRequestBuilderVanilla; spec=cls.INPUT_TYPES()
  self.assertEqual(set(spec['required']),{'flavour_profile','reference_context','direction','duration_seconds'})
  self.assertEqual(set(spec['optional']),{'audio_in','video_in'})
  old=H3DirectorContextRequestBuilder.INPUT_TYPES()
  self.assertTrue({'pin_specs','hunting','hunt_count','length'}<=set(old['optional']))
  self.assertIn('reference_roles',old['required'])
  self.assertEqual(set(H3DirectorContextRequestBuilderBundle.INPUT_TYPES()['required']),{'flavour_profile','reference_context','timeline_bundle','direction'})
  c,_,_=build_context(use_refmods=False,previews=False)
  for duration in (3.7,5.2,12.0):
   args=('A curtain moves.',duration,NEUTRAL_FLAVOUR,c)
   self.assertEqual(cls().build(*args),H3DirectorContextRequestBuilder().build(*args))
 def test_example_names(self):
  self.assertEqual({p.name for p in (ROOT/'examples').glob('*.json')}, {'H3-Director-Portable-Vanilla.json','H3-Director-Portable-OBVPM-LlamaCpp.json','H3-Director-Portable-OBVPM-OpenAI.json','H3-Director-Portable-OBVPM-Ollama.json'})
 def test_workspaces(self):
  for p in (ROOT/'examples').glob('*.json'):
   j=json.loads(p.read_text()); graphs=[j,*j['definitions']['subgraphs']]
   for g in graphs:
    nodes={n['id']:n for n in g['nodes']}; links={}
    for link in g['links']:
     l=dict(zip(('id','origin_id','origin_slot','target_id','target_slot','type'),link)) if isinstance(link,list) else link
     lid,a,b,ai,bi,t=(l[k] for k in ('id','origin_id','target_id','origin_slot','target_slot','type'));links[lid]=l
     s=g['inputs'][ai] if a==-10 else nodes[a]['outputs'][ai];d=g['outputs'][bi] if b==-20 else nodes[b]['inputs'][bi]
     self.assertIn(s['type'],(t,'*'));self.assertIn(d['type'],(t,'*'));self.assertIn(lid,s['linkIds'] if a==-10 else s['links']);self.assertTrue(lid in d['linkIds'] if b==-20 else d['link']==lid)
    for n in nodes.values():
     for i,v in enumerate(n.get('inputs',[])):
      if v.get('link') is not None:self.assertEqual((links[v['link']]['target_id'],links[v['link']]['target_slot']),(n['id'],i))
     for i,v in enumerate(n.get('outputs',[])):
      for lid in v.get('links') or []:self.assertEqual((links[lid]['origin_id'],links[lid]['origin_slot']),(n['id'],i))
     version=n.get('properties',{}).get('ver')
     if version is not None:
      self.assertRegex(version,r'^(?:unknown|[0-9a-f]{40}|(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?)$')
     if n['type'].startswith('H3Director'):
      self.assertIn(n['type'],pkg.NODE_CLASS_MAPPINGS);self.assertEqual(n['properties']['ver'],'0.7.3')
     w=n.get('widgets_values_named',{})
     if n['type'] in ('H3DirectorAnalysisSnapshot','H3DirectorShotState'):self.assertIs(w['materialized'],False)
     if n['type']=='H3DirectorShotState':self.assertFalse(n['properties'].get('director_auto_approve_v1',False))
     if n['type']=='LlamaCppMtmd_CreateSession':self.assertEqual(w['model_path'],'');self.assertEqual(w['mmproj_path'],'[none]');self.assertEqual(w['n_ctx'],8192)
     if n['type']=='LlamaCppMtmd_Generate':self.assertIs(w['session_unload'],True)
   builder=next(n for n in j['nodes'] if 'RequestBuilder' in n['type']);self.assertEqual(builder['widgets_values'][0],'')
   if 'Vanilla' in p.name:
    self.assertEqual(builder['type'],'H3DirectorContextRequestBuilderVanilla');self.assertEqual({i['name'] for i in builder['inputs']}, {'flavour_profile','reference_context','direction','duration_seconds','audio_in','video_in'});self.assertFalse(any(n['type'] in ('GetNode','SetNode') for n in j['nodes']))
   else:self.assertEqual(builder['type'],'H3DirectorContextRequestBuilderBundle')

 def test_no_private_workspace_state(self):
  for p in (ROOT/'examples').glob('*.json'):
   raw=p.read_text(); j=json.loads(raw)
   for marker in ('/home/','RebelYell','Farrah','Kristina','comfyui-obvpm-pro-extensions','data:image/','sk-proj-'):
    self.assertNotIn(marker,raw,p.name)
   for g in [j,*j['definitions']['subgraphs']]:
    for n in g['nodes']:
     t=n['type']; w=n.get('widgets_values_named',{}); props=n.get('properties',{})
     for k in ('direction','shot_direction','shot_h3_prompt','shot_analysis','shot_gen2_thinking','shot_gen2_raw_json','shot_validation','snapshot_raw_analysis','snapshot_director_context','prompt_text'):
      if t.startswith('H3Director') and k in w:self.assertEqual(w[k],'',(p.name,t,k))
     if t.startswith('H3DirectorContextPrepare'):self.assertIn(json.loads(w['editor_state'] or '{}'),({}, {'_picture_schema':2}))
     if t=='H3DirectorOpenAIGenerate':
      self.assertEqual(w['model'],'');self.assertEqual(w['api_key_env'],'');self.assertEqual(w['base_url'],'http://localhost:1234/v1')
     if t=='OllamaImageList_Connectivity':
      self.assertEqual(w['model'],'');self.assertEqual(w['url'],'http://127.0.0.1:11434')
     for k in props:self.assertFalse(k.startswith(('director_history','director_prepared','director_reservation')),(p.name,t,k))

 def test_restore_groups_v073(self):
  for p in (ROOT/'examples').glob('*.json'):
   data=json.loads(p.read_text()); groups={g['title']:g['bounding'] for g in data['groups']}
   def inside(bounds):
    x,y,w,h=bounds
    return {n['id'] for n in data['nodes'] if x<=n['pos'][0]<=x+w and y<=n['pos'][1]<=y+h}
   recipe={n['id'] for n in data['nodes'] if n['type']=='H3DirectorRecipePrompt'}
   self.assertEqual(len(recipe),1,p.name)
   self.assertEqual(inside(groups['Director Prompt [restore]']),recipe,p.name)
   engine='Director Engine' if 'Vanilla' in p.name else 'Director Engine [restore]'
   core_ids={g['id'] for g in data['definitions']['subgraphs']}
   expected={n['id'] for n in data['nodes'] if n['type'] in core_ids or n['type']=='H3DirectorShotState'}
   self.assertEqual(len(expected),2,p.name)
   self.assertEqual(inside(groups[engine]),expected,p.name)
   input_types={'H3DirectorFlavour','H3DirectorContextRequestBuilderBundle','H3DirectorContextRequestBuilderVanilla','H3DirectorContextPrepareBundle','H3DirectorContextPrepare'}
   self.assertTrue({n['id'] for n in data['nodes'] if n['type'] in input_types}<=inside(groups['Director Inputs [restore]']),p.name)
   for graph in [data,*data['definitions']['subgraphs']]:
    for node in graph['nodes']:
     self.assertNotIn('director_request_history_v1',node.get('properties',{}),p.name)
     self.assertNotIn('director_snapshot_project_v1',node.get('properties',{}),p.name)
     self.assertNotIn('director_analysis_snapshot_v1',node.get('widgets_values_named',{}),p.name)
     self.assertNotIn('[Director manual approval v1:',str(node.get('widgets_values',[])),p.name)
