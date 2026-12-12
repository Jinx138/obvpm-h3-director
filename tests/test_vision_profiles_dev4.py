"""Neutral tests for resource policies, independent of physical GPUs/backends."""
import json
from unittest import TestCase
from unittest.mock import patch
from test_context_prepare import build_context
from test_dev15c_boundaries import START, TARGET, recovered, nodes, NEUTRAL_FLAVOUR
from test_dev15d_budget import decoded
from test_release_rc1 import ROOT
from character_dev05 import vision_profiles as vp
from character_dev05.vision_budget import H3DirectorVisionBudget
from character_dev05 import nodes as cleanup_nodes
import torch


def settings(environment='Ollama Local', profile='Auto', quality='Adaptive', model='gemma4-test:q6', url='http://127.0.0.1:11434', ctx=49152):
    return H3DirectorVisionBudget().build(1000000,250000,environment,profile,quality,model,url,{'num_ctx':ctx})[0]


class VisionProfiles(TestCase):
    def test_metadata_and_names(self):
        for arch,family in [('gemma4moe','Gemma 4'),('gemma4','Gemma 4'),('qwen2vl','Qwen 2.5 VL'),('qwen35moe','Qwen 3.x Vision')]:
            self.assertEqual(vp.metadata_profile({'capabilities':['vision'],'model_info':{'general.architecture':arch}}),family)
        self.assertEqual(vp.name_profile('qwen36-hauhau:q4'),'Qwen 3.x Vision')
        self.assertEqual(vp.name_profile('vendor/gemma-4-model'),'Gemma 4')
        self.assertEqual(vp.name_profile('unrelated'),'Generic')

    def test_remote_auto_never_probes_gpu_or_server(self):
        for env,url in [('Ollama Remote','http://localhost:11434'),('Ollama Local','http://192.168.1.3:11434'),('Remote / Custom','https://example.invalid')]:
            with patch.object(vp,'local_gpu_memory') as gpu, patch.object(vp,'ollama_metadata') as api:
                budget,info=vp.resolve_profile(settings(environment=env,url=url),6)
            self.assertEqual(budget,{'picture_max_pixels':0,'boundary_max_pixels':0})
            self.assertEqual(info['profile'],'Disabled');gpu.assert_not_called();api.assert_not_called()

    def test_cold_and_resident_adaptive(self):
        s=settings(); meta={'capabilities':['vision'],'model_info':{'general.architecture':'gemma4'}}
        for rows,free,quality in [([],20,'Economy'),([{'model':s['model'],'size':20,'size_vram':20,'context_length':49152}],10,'High'),([{'model':s['model'],'size':20,'size_vram':20,'context_length':49152}],6,'Balanced'),([{'model':s['model'],'size':20,'size_vram':20,'context_length':49152}],3,'Economy'),([{'model':s['model'],'size':20,'size_vram':19,'context_length':49152}],20,'Economy'),([{'model':s['model'],'size':20,'size_vram':20,'context_length':8192}],20,'Economy')]:
            with patch.object(vp,'ollama_metadata',side_effect=[meta,{'models':rows}]),patch.object(vp,'local_gpu_memory',return_value=(free*vp.GIB,32*vp.GIB)):
                budget,info=vp.resolve_profile(s,4)
            self.assertEqual(info['quality'],quality)
            self.assertEqual(budget['picture_max_pixels'],vp.TIERS['Gemma 4'][('Economy','Balanced','High').index(quality)])

    def test_explicit_profiles_and_unavailable_gpu(self):
        for profile in vp.TIERS:
            for i,quality in enumerate(('Economy','Balanced','High')):
                budget,_=vp.resolve_profile(settings(profile=profile,quality=quality),5)
                self.assertEqual(budget['picture_max_pixels'],vp.TIERS[profile][i]);self.assertEqual(budget['boundary_max_pixels'],vp.TIERS[profile][i])
        with patch.object(vp,'ollama_metadata',return_value=None),patch.object(vp,'local_gpu_memory',return_value=None):
            _,info=vp.resolve_profile(settings(),5);self.assertEqual(info['quality'],'Economy')
        b,_=vp.resolve_profile(settings(profile='Legacy'),5);self.assertEqual(b,{'picture_max_pixels':1000000,'boundary_max_pixels':250000})

    def test_cleanup_optional_and_remote(self):
        cleanup=cleanup_nodes.H3DirectorVRAMCleanup()
        for env,url,enabled,expected in [('Ollama Local','http://127.0.0.1:11434',True,True),('Ollama Local','http://192.168.1.3:11434',True,False),('Ollama Remote','http://localhost:11434',True,False),('Ollama Local','http://localhost:11434',False,False),('llama.cpp Local','',True,True)]:
            payload={'vision_budget':settings(environment=env,url=url)}
            with patch.object(cleanup_nodes,'_free_comfy_vram_for_external_llm') as free:
                self.assertIs(cleanup.cleanup(payload,enabled,url or None)[0],payload)
                self.assertEqual(free.called,expected)
        with patch.object(cleanup_nodes,'_free_comfy_vram_for_external_llm') as free:
            payload={'vision_budget':settings(environment='Ollama Remote',profile='Custom',url='http://localhost:11434')}
            cleanup.cleanup(payload,True,'http://localhost:11434');free.assert_not_called()

    def test_actual_picture_and_boundary_count(self):
        original=torch.zeros(1,800,1200,3)
        p,_,_=build_context(pictures={7:original},previews=False,vision_budget=settings(profile='Gemma 4',quality='Economy'))
        self.assertIs(p['images'][1],original)
        with patch.object(nodes,'resolve_source_path',side_effect=lambda spec:spec['source_path']),patch.object(nodes,'decode_frame',side_effect=decoded),patch.object(nodes,'recover_director_state',side_effect=recovered):
            r=nodes.H3DirectorContextRequestBuilderBundle().build('Aster walks through a gallery.',NEUTRAL_FLAVOUR,p,{'pin_specs':[START,TARGET],'length':192})['result']
        scaling=json.loads(r[3])['continuity']['vision_input_scaling']
        self.assertEqual(scaling['profile']['image_count'],5);self.assertEqual(scaling['max_pixels_per_image'],322560)
        self.assertEqual(len(r[2]),5);self.assertLessEqual(r[2][0].shape[1]*r[2][0].shape[2],322560)
        self.assertEqual(original.shape,(1,800,1200,3))

    def test_portable_workspaces_defer_vision_budget(self):
        for path in (ROOT/'examples').glob('*.json'):
            d=json.loads(path.read_text());sg=d['definitions']['subgraphs'][0];nodes=d['nodes']+sg['nodes']
            self.assertFalse(any(n['type'] in ('H3DirectorVisionBudget','H3DirectorVRAMCleanup') for n in nodes))
            for n in nodes:
                for i in n.get('inputs',[]):
                    if i['name']=='vision_budget':self.assertIsNone(i.get('link'))
            handoffs=[n for n in sg['nodes'] if n['type']=='H3DirectorVRAMHandoff']
            if 'OpenAI' in path.name:self.assertFalse(handoffs)
            else:
                self.assertEqual(len(handoffs),1);self.assertTrue(handoffs[0]['widgets_values_named']['enabled'])
                links={l['id']:l for l in sg['links']};gen=next(n for n in sg['nodes'] if n['type'] in ('OllamaImageList_Generate','LlamaCppMtmd_Generate') and any(i['name']=='images' and i.get('link') is not None for i in n['inputs']))
                for key in ('system','prompt'):
                    inp=next(i for i in gen['inputs'] if i['name']==key)
                    self.assertEqual(links[inp['link']]['origin_id'],handoffs[0]['id'])
