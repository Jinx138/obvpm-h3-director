import json
import unittest
import torch
from test_character_context import setup_refs
from test_refmod_context import mod
from character_dev05.context_prepare import build_context, scale_picture, H3DirectorContextPrepare
from character_dev05.character_contract import unpack_prepared_context, prepared_brief, resolve_cast_subjects, cast_allowed_subjects, align_endpoint_reference_map


def img(v=.5):return torch.full((1,12,16,3),v)


class ContextPrepareTests(unittest.TestCase):
    def test_sparse_native_numbering_and_defaults(self):
        a,b,c=img(.1),img(.2),img(.3)
        p,s,u=build_context(use_refmods=False,pictures={1:a,3:b,7:c},previews=False)
        self.assertEqual([(r['input_slot'],r['picture']) for r in p['reference_map']],[(1,1),(3,2),(7,3)])
        self.assertEqual([x['character_id'] for x in p['characters']],['C1','C2'])
        self.assertEqual([x['pictures'][0]['picture'] for x in p['characters']],[1,2])
        self.assertEqual(p['reference_map'][2]['role'],'environment')
        self.assertIs(p['images'][3],c)
        self.assertIn('picture_7 -> <Picture 3>',s)
        self.assertEqual([n for n,_ in unpack_prepared_context(p)[0]],[1,2,3])
        self.assertEqual(H3DirectorContextPrepare.RETURN_NAMES,('reference_context','status'))
    def test_empty_and_scene_only(self):
        p,_,_=build_context(previews=False)
        self.assertEqual(unpack_prepared_context(p),([],[],[]))
        p,_,_=build_context(pictures={7:img()},previews=False)
        self.assertEqual(p['characters'],[]);self.assertEqual(p['reference_map'][0]['picture'],1)
    def test_all_nine_and_two_per_char(self):
        p,_,_=build_context(pictures={i:img(i/10) for i in range(1,10)},use_refmods=False,previews=False)
        self.assertEqual([len(c['pictures']) for c in p['characters']],[2,2,2])
        self.assertEqual([r['picture'] for r in p['reference_map']],list(range(1,10)))
        self.assertEqual([r['role'] for r in p['reference_map'][6:]],['environment','auto','auto'])
        self.assertEqual(p['characters'][0]['pictures'][0]['purpose'],'identity anchor')
    def test_refmods_only_stable_and_read_only(self):
        f,k=setup_refs();stack=[(k,1),(f,.6)]
        a,_,_=build_context(stack,previews=False);b,_,_=build_context(stack[::-1],previews=False)
        self.assertEqual(a['characters'],b['characters']);self.assertEqual([c['name'] for c in a['characters']],['Farrah','Kristina'])
        self.assertTrue(all(c['refmod_visual'] for c in a['characters']))
        self.assertEqual(a['reference_map'],[]);self.assertEqual(stack,[(k,1),(f,.6)])
    def test_hybrid_auto_and_explicit_assignment(self):
        f,k=setup_refs();stack=[(f,1),(k,1)]
        _,_,u=build_context(stack,previews=False);r=next(x for x in u['references'] if x['name']=='Farrah')
        state={r['reference_id']:{'fingerprints':r['fingerprints'],'name':'Farrah','description':'Edited','character_slot':'2'},'_picture_options':{'4':{'purpose':'current outfit'},'8':{'role':'object','label':'phone'}}}
        p,_,_=build_context(stack[::-1],editor_state=json.dumps(state),pictures={1:img(),4:img(),5:img(),7:img(),8:img()},previews=False)
        self.assertEqual([c['name'] for c in p['characters']],['Kristina','Farrah','Character 3'])
        self.assertEqual(p['characters'][1]['description'],'Edited')
        self.assertEqual(p['characters'][1]['pictures'],[{'picture':2,'purpose':'current outfit'}])
        self.assertFalse(p['characters'][2]['refmod_visual']);self.assertEqual(p['reference_map'][-1]['role'],'object')
        self.assertEqual(p['reference_map'][-1]['label'],'phone')
    def test_disable_only_semantics_and_audio_warning(self):
        f,_=setup_refs();a=mod('Farrah_Audio','audio','voice')
        p,s,u=build_context([(f,1),(a,.2)],use_refmods=False,pictures={1:img()},previews=False)
        self.assertFalse(p['characters'][0]['refmod_visual']);self.assertTrue(u['audio_warning']);self.assertIn('still active in the generation stack',s)
    def test_scaling_and_thumbnails_not_in_contract(self):
        original=torch.rand(1,1200,1600,3);saved=original.clone()
        p,_,u=build_context(pictures={7:original},previews=True)
        scaled=p['images'][1];self.assertLessEqual(scaled.shape[1]*scaled.shape[2],1_000_000)
        self.assertTrue(torch.equal(original,saved));self.assertTrue(p['vision_sizing'][0]['scaled'])
        self.assertIn('preview',u['reference_map'][0]);self.assertNotIn('preview',p['reference_map'][0]);json.dumps(p['reference_map'])
        small=img();self.assertIs(scale_picture(small)[0],small)
    def test_prepared_roles_and_placeholder_name(self):
        p,_,_=build_context(pictures={1:img(),2:img(),7:img()},previews=False)
        brief=prepared_brief({'user_overrides':{'1':{'role':'character','label':'Alex'},'3':{'role':'object','label':'set'}}},p['characters'],p['reference_map'])
        self.assertEqual(brief['user_overrides']['1']['label'],'Alex')
        self.assertEqual(brief['user_overrides']['2']['role'],'character');self.assertEqual(brief['user_overrides']['3']['role'],'object')
        a={'subjects':[{'subject':4,'character_id':'C1','name':'Alex','source_pictures':[1]}]}
        cast,issues=resolve_cast_subjects(a,p['characters']);self.assertFalse(issues);self.assertEqual(a['subjects'][0]['name'],'Alex');self.assertEqual(a['subjects'][0]['source_pictures'],[1,2])
        self.assertNotIn('name',cast_allowed_subjects({4:{1,2}},cast)[0])
    def test_invalid_map_and_batches(self):
        p,_,_=build_context(pictures={7:img()},previews=False)
        p['reference_map'][0]['picture']=7
        with self.assertRaisesRegex(ValueError,'Invalid Reference Map'):unpack_prepared_context(p)
        with self.assertRaisesRegex(ValueError,'not a batch'):build_context(pictures={1:torch.zeros(2,2,2,3)},previews=False)
    def test_explicit_collision_fails_at_builder(self):
        f,k=setup_refs();stack=[(f,1),(k,1)];_,_,u=build_context(stack,previews=False)
        state={r['reference_id']:{'fingerprints':r['fingerprints'],'character_slot':'1'} for r in u['references'] if not r.get('picture_only')}
        p,s,_=build_context(stack,editor_state=json.dumps(state),previews=False)
        self.assertIn('two explicitly assigned RefMods',s)
        with self.assertRaisesRegex(ValueError,'Context Prepare'):unpack_prepared_context(p)
    def test_endpoint_map_remaps_without_mutating_provenance(self):
        old=[{'input_slot':1,'picture':1},{'input_slot':3,'picture':2},{'input_slot':7,'picture':3}]
        current=[{'input_slot':3,'picture':1},{'input_slot':7,'picture':2}]
        analysis=json.dumps({'director_reference_map':old})
        subjects=[{'subject':1,'source_pictures':[3],'definition':'<Subject 1> is the room from <Picture 3>.'}]
        state={'analysis':analysis,'subject_contract':subjects,'scene_contract':{'subjects':subjects,'picture_roles':[{'picture':3,'role':'environment'}]}}
        self.assertIn('reconciled',align_endpoint_reference_map(state,current))
        self.assertEqual(state['scene_contract']['subjects'][0]['source_pictures'],[2]);self.assertIn('<Picture 2>',state['subject_contract'][0]['definition'])
        self.assertEqual(state['analysis'],analysis);self.assertEqual(subjects[0]['source_pictures'],[3])
    def test_unknown_endpoint_map_does_not_inherit_numeric_owner(self):
        state={'analysis':'{}','scene_contract':{'subjects':[{'source_pictures':[1],'definition':'a room from <Picture 1>'}]}}
        self.assertIn('unavailable',align_endpoint_reference_map(state,[{'input_slot':7,'picture':1}]))
        self.assertEqual(state['scene_contract']['subjects'][0]['source_pictures'],[])
        self.assertNotIn('<Picture',state['scene_contract']['subjects'][0]['definition'])
    def test_native_node_payload_ui(self):
        result=H3DirectorContextPrepare().build(False,picture_7=img())
        data=json.loads(result['ui']['context_prepare_ui'][0]);self.assertEqual(data['reference_map'][0]['picture'],1)
        self.assertEqual(result['result'][0]['schema'],'h3_director_reference_context')

if __name__=='__main__':unittest.main()
