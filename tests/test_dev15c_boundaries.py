"""Synthetic delivered-frame and current-reference regressions for dev15c.

Mock frame decoding only; run the actual request builder and composer. No GPU,
LLM, private workflow, or native OBVPM execution required.
"""
import copy
import importlib
import json
import unittest
from unittest.mock import patch
from PIL import Image
import torch
from fixture_flavour import NEUTRAL_FLAVOUR, neutral_manifests
from test_rc18_dialogue_authority import NAME, nodes, analyst, context

continuity = importlib.import_module(NAME + '.continuity')
refs = importlib.import_module(NAME + '.reference_bindings')


def pin(side, start, frames, delivered, cut=None, **extra):
    p = {'place':side, 'source_kind':'clip', 'source_path': side+'.mp4',
         'source_start':start, 'source_frames':frames, 'take_from':'at_frame',
         'source':{'meta':{'delivered_frames':str(delivered)}},
         'tl_cut':cut, 'mode':'masked'}
    p.update(extra)
    return p


# Reconstructed solely from the reported delivered-frame coordinates.
START = pin('before',85,22,124,120)
TARGET = pin('after',16,39,123,None,mask_free_head=17)


def reference_context():
    return {'schema':'h3_director_reference_context','schema_version':1,
            'images':{1:torch.zeros(1,16,16,3)},
            'reference_map':[{'input_slot':2,'picture':1,'character_slot':None,
                              'role':'environment','label':'room','purpose':'environment'}],
            'characters':[{'character_id':'C1','name':'Aster','description':'Adult dancer',
                           'refmod_visual':True,'pictures':[]}],
            'vision_sizing':[{'source':'picture_1','scaled':False}]}


def recovered(path):
    prior = ('subject_definitions:\n<Subject 1> is Aster.\n'
             '<Subject 2> is a robot.\n<Subject 3> is the room from <Picture 1>.\nsummary:\nEarlier clip.')
    old = {'subjects':[{'subject':3,'kind':'environment','source_pictures':[1], 'description':'room'}],
           'director_reference_map':[{'input_slot':2,'picture':1}],
           'reference_contract':{'picture_roles':[{'picture':1,'role':'environment','label':'room'}]}}
    return {'h3_prompt':prior,'analysis':json.dumps(old),'direction':'Robot enters later.','source':'test'}


def decoded(path, frame):
    return Image.new('RGB',(16,16),(frame,0,0)), frame


def build(pins):
    with patch.object(nodes,'resolve_source_path',side_effect=lambda spec:spec['source_path']), \
         patch.object(nodes,'decode_frame',side_effect=decoded), \
         patch.object(nodes,'recover_director_state',side_effect=recovered):
        return nodes.H3DirectorContextRequestBuilderBundle().build(
            'Aster dances.',NEUTRAL_FLAVOUR,reference_context(),
            {'pin_specs':pins,'length':243,'hunting':False})['result']


class BoundaryTests(unittest.TestCase):
    def test_exact_report_coordinates(self):
        self.assertEqual(continuity.boundary_frame_index(START,'start'),106)
        self.assertEqual(continuity.boundary_frame_index(TARGET,'target'),16)
        self.assertEqual(continuity.narrative_boundary_frame_index(START,'start'),119)
        self.assertEqual(continuity.narrative_boundary_frame_index(TARGET,'target'),0)

    def test_stamped_null_vs_missing(self):
        s=pin('before',85,39,124,None)
        self.assertEqual(continuity.narrative_boundary_frame_index(s,'start'),123)
        del s['tl_cut']
        self.assertIsNone(continuity.narrative_boundary_frame_index(s,'start'))

    def test_nonzero_target_cut(self):
        p=pin('after',34,39,123,20)
        self.assertEqual(continuity.narrative_boundary_frame_index(p,'target'),20)

    def test_unresolved_unsupported_invalid(self):
        for p in (dict(TARGET,via={'source_path':'other.mp4'}),
                  dict(TARGET,source_kind='clip_pixels'),dict(TARGET,tl_cut=123),
                  dict(TARGET,tl_cut=-1),dict(TARGET,tl_cut=True),dict(TARGET,tl_cut=2.5),
                  dict(TARGET,source={}),dict(TARGET,tl_cut='garbage')):
            self.assertIsNone(continuity.narrative_boundary_frame_index(p,'target'),p)
        self.assertIsNone(continuity.narrative_boundary_frame_index(dict(START,tl_cut=0),'start'))

    def test_bridge_image_order_and_no_new_picture_labels(self):
        orig=copy.deepcopy([START,TARGET]); pins=copy.deepcopy(orig)
        r=build(pins); c=json.loads(r[3]); d=json.loads(r[5]); images=r[2]
        self.assertEqual(orig,pins)
        self.assertEqual(c['picture_slots'],[1]); self.assertEqual(c['duration_frames'],243)
        self.assertEqual(len(images),5)
        self.assertEqual([round(float(i[0,0,0,0])*255) for i in images],[0,106,119,16,0])
        for key,tech,narr,ti,ni,offset in [('start',106,119,2,3,13),('target',16,0,4,5,-16)]:
            s=d[key+'_endpoint']; self.assertEqual(s['decoded_boundary_frame'],tech)
            self.assertEqual(s['narrative_decoded_frame'],narr)
            self.assertEqual(s['llm_image_position'],ti); self.assertEqual(s['narrative_llm_image_position'],ni)
            self.assertEqual(s['narrative_offset_frames'],offset)
            self.assertTrue(s['narrative_frame_found'])
        self.assertEqual(d['target_endpoint']['mask_free_head'],17)
        self.assertEqual([x['source'] for x in d['vision_input_scaling']['images']],
                         ['picture_1','start_boundary','start_narrative_boundary','target_boundary','target_narrative_boundary'])
        self.assertIn('LLM image #5 is the DIRECTOR-ONLY narrative TARGET cut',r[1])
        self.assertIn('technical preview frame 16, narrative cut frame 0',r[1])
        self.assertIn('not evidence of presence',r[1])
        self.assertNotIn('"endpoint_subject"',r[1]); self.assertNotIn('Robot enters later.',r[1])

    def test_no_extra_frame_for_same_cut_and_legacy(self):
        p=pin('after',0,39,123,None)
        for spec in (p,{k:v for k,v in p.items() if k!='tl_cut'}):
            r=build([spec]); d=json.loads(r[5]); self.assertEqual(len(r[2]),2)
            self.assertEqual(d['operation'],'prepend')
            self.assertEqual(d['target_endpoint']['narrative_frame_found'],'tl_cut' in spec)
            if 'tl_cut' in spec:
                self.assertEqual(d['target_endpoint']['narrative_llm_image_position'],2)
        r=build([]); self.assertEqual(len(r[2]),1); self.assertEqual(json.loads(r[5])['operation'],'new')

    def test_extend_and_prepend_independently(self):
        for spec,op,key in ((START,'extend','start'),(TARGET,'prepend','target')):
            r=build([spec]); d=json.loads(r[5]); self.assertEqual(d['operation'],op)
            self.assertEqual(len(r[2]),3); self.assertEqual(d[key+'_endpoint']['narrative_llm_image_position'],3)

    def test_unresolved_narrative_decode_not_substituted(self):
        def decode(path,i):
            return decoded(path, min(i,110))
        with patch.object(nodes,'resolve_source_path',return_value='before.mp4'), \
             patch.object(nodes,'decode_frame',side_effect=decode), \
             patch.object(nodes,'recover_director_state',return_value={}):
            images=[]; s,_=nodes.H3DirectorRequestBuilder._load_endpoint(START,'start',images,0)
        self.assertEqual(len(images),1); self.assertTrue(s['frame_found'])
        self.assertFalse(s['narrative_frame_found']); self.assertIsNone(s['narrative_llm_image_position'])
        self.assertIn('could not be resolved separately',s['director_note'])

    def test_unsupported_through_pin_falls_back(self):
        r=build([dict(TARGET,via={'source_path':'other.mp4'})]); d=json.loads(r[5])
        self.assertEqual(len(r[2]),2); self.assertFalse(d['target_endpoint']['narrative_frame_found'])
        self.assertTrue(any('not resolved' in w for w in d['warnings']))


class ReferenceTests(unittest.TestCase):
    def test_historical_id_removed_only_in_prompt_view(self):
        old={'subjects':[{'subject':7,'definition':'<Subject 7> is a robot near <Subject 4> from <Picture 9>.','source_pictures':[9]}],
             'picture_roles':[{'picture':9,'role':'character'}]}
        copy_before=copy.deepcopy(old)
        clean=refs.endpoint_prompt_facts(old,[])
        self.assertEqual(old,copy_before)
        self.assertEqual(clean['subjects'][0]['source_pictures'],[])
        self.assertEqual(clean['picture_roles'],[])
        self.assertNotIn('<Subject ',json.dumps(clean)); self.assertNotIn('<Picture ',json.dumps(clean)); self.assertNotIn('endpoint_subject',json.dumps(clean))
        self.assertIn('robot',json.dumps(clean))

    def test_endpoint_fallback_never_prefers_historical_id_or_removed_actor_id(self):
        m,_=refs.reconcile_endpoint_subjects({1:set()},[{'subjects':[{'subject':9,'source_pictures':[1]}]}],
                     [{'picture':1,'role':'environment'}],{1},reserved_ids={2,3})
        self.assertEqual(m,{1:set(),4:{1}})

    def test_two_pass_current_room_binding_and_unbound_actor(self):
        r=build([START,TARGET]); a=analyst(speech_mode='none')
        a['intent'].update(speech_request={'mode':'none','required':False,'utterances':[]},story_goal='Solo dance',
                           director_notes='Robot is only needed in the technical transition.')
        a['asset_analysis']=[{'picture':1,'primary_role':'environment','label':'room','description':'room'}]
        a['subjects']=[{'subject':1,'character_id':'C1','name':'Aster','kind':'person','source_pictures':[],'description':'Adult dancer'},
                       {'subject':2,'name':'room','kind':'environment','source_pictures':[1],'description':'room'},
                       {'subject':3,'name':'robot','kind':'person','source_pictures':[],'description':'Robot'}]
        a['reference_strategy']={'subject_only_pictures':[1]}
        a['performance_tracks']=[{'actor_id':'dancer','reference_subject':1,'identity':'Aster'},
                                 {'actor_id':'robot','reference_subject':3,'identity':'Robot','timing':'handoff only'}]
        system,prompt,normalized,ctx,_=nodes.H3DirectorAnalysisCompose().compose_request(json.dumps(a),r[3])['result']
        data=json.loads(normalized)
        self.assertEqual({e['subject']:e['source_pictures'] for e in data['reference_contract']['allowed_subjects']},{1:[],2:[1]})
        self.assertEqual(data['performance_tracks'][1]['reference_subject'],None)
        self.assertEqual(data['performance_tracks'][1]['timing'],'handoff only')
        self.assertNotIn('"endpoint_subject"',prompt); self.assertIn('"endpoint_subject"',normalized)
        self.assertIn('narrative TARGET cut',prompt); self.assertIn('handoff',system)
        self.assertEqual(json.loads(ctx)['picture_slots'],[1])
        good=('subject_definitions:\n<Subject 1> is Aster, the adult dancer.\n'
              '<Subject 2> is the room from <Picture 1>.\nsummary:\n[video continuation + reference generation] Aster dances.\n'
              'retention_analysis:\n<Subject 1> (appears in [Shot 1]): fully_preserved - identity retained.\n'
              '<Subject 2> (appears in [Shot 1]): fully_preserved - room retained.\n'
              'detailed_description:\n[Shot 1] <Subject 1> dances in <Subject 2>. At the handoff the robot is glimpsed at the edge.\n'
              'overall_soundscape:\nRoom tone.\nnon_diegetic_music:\nN/A')
        validator=nodes.H3DirectorResponseValidator()
        report=validator.validate(good,normalized,ctx)[3]; self.assertNotIn('FAIL',report,report)
        bad=good.replace('<Subject 2>','<Subject 3>')
        self.assertIn('FAIL',validator.validate(bad,normalized,ctx)[3])

    def test_neutral_prompt_scope(self):
        r=build([]); self.assertNotIn('technical preview',r[0]); self.assertNotIn('narrative cut',r[0])
        self.assertEqual(json.loads(r[3])['prompt_policy_version'],nodes.SKILL_VERSION)

if __name__=='__main__': unittest.main()
