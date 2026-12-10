import importlib.util
import json
from pathlib import Path
import sys
import unittest
import torch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('character_dev05',ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
pkg=importlib.util.module_from_spec(spec);sys.modules[spec.name]=pkg;spec.loader.exec_module(pkg)
from character_dev05.character_context import build_characters, H3DirectorCharacterContext
from character_dev05.character_contract import (merge_character_inputs,character_brief,analyst_system,analyst_context,resolve_cast_subjects,cast_allowed_subjects,composer_system,validate_cast_definitions)
from test_refmod_context import mod, jpeg


def setup_refs():
    f=mod('Farrah_RefMod_Visual',enc_frames={'enc_0':jpeg()})
    k=mod('Kristina_RefMod_Visual',enc_frames={'enc_0':jpeg()})
    return f,k

class TestCharacter(unittest.TestCase):
    def test_refmods_only_stable(self):
        f,k=setup_refs()
        a,_,_=build_characters([(k,1),(f,1)],previews=False)
        b,_,_=build_characters([(f,1),(k,1)],previews=False)
        self.assertEqual([x.get('name') for x in a],['Farrah','Kristina',None]);self.assertEqual(a,b)
        self.assertEqual(H3DirectorCharacterContext.RETURN_NAMES,('character_1','character_2','character_3','status'))
    def test_hybrid_global_slots(self):
        f,k=setup_refs();stack=[(f,1),(k,1)]
        _,_,ui=build_characters(stack,previews=False)
        state={}
        for i,r in enumerate(ui['references'][:2]):
            state[r['reference_id']]={'name':r['name'],'description':r['director_description'],'role':'character','fingerprints':r['fingerprints'],'character_slot':str(i+1),'pictures':[{'picture':2*i+1,'purpose':'identity anchor'},{'picture':2*i+2,'purpose':'current outfit'}]}
        imgs={n:torch.ones((1,4,4,3))*n for n in range(1,6)}
        contexts,_,_=build_characters(stack,editor_state=json.dumps(state),pictures={n:imgs[n] for n in range(1,5)},previews=False)
        merged,cast=merge_character_inputs([(5,imgs[5])],contexts)
        self.assertEqual([n for n,_ in merged],list(range(1,6)))
        self.assertIs(merged[4][1],imgs[5]);self.assertIs(merged[0][1],imgs[1]);self.assertEqual(cast[0]['pictures'][1]['picture'],2)
        self.assertNotIn('images',cast[0]);json.dumps(cast)
        brief=character_brief({'user_overrides':{'5':{'role':'environment','label':'room'}}},cast)
        self.assertEqual(brief['user_overrides']['1']['label'],'Farrah');self.assertEqual(brief['user_overrides']['5']['role'],'environment')
    def test_sparse_and_empty(self):
        f,_=setup_refs();ctx,_,_=build_characters([(f,1)],previews=False)
        pics,cast=merge_character_inputs([(5,'room')],ctx)
        self.assertEqual(pics,[(5,'room')]);self.assertEqual(cast[0]['pictures'],[])
        self.assertEqual(merge_character_inputs([(7,'x'),(2,'y'),(1,None)],[None,None,None]),([(2,'y'),(7,'x')],[]))
    def test_picture_only(self):
        state={'picture_character_2':{'name':'Alex','pictures':[{'picture':7,'purpose':'identity anchor'}]}}
        out,status,_=build_characters(editor_state=json.dumps(state),pictures={7:'image'},previews=False)
        self.assertFalse(out[0]['active']);self.assertTrue(out[1]['active']);self.assertFalse(out[1]['refmod_visual_active']);self.assertFalse(out[2]['active'])
        self.assertEqual(merge_character_inputs([],out)[0],[(7,'image')]);self.assertNotIn('No active RefMods',status)
    def test_audio_warn_and_no_audio_context(self):
        f,_=setup_refs();a=mod('Farrah_RefMod_Audio','audio','voice',description='different voice text')
        out,status,_=build_characters([(f,1),(a,.2)],previews=False)
        self.assertIn('AUDIO REFMODS ACTIVE',status);self.assertNotIn('different voice text',out[0]['director_description'])
        self.assertNotIn('audio',json.dumps(merge_character_inputs([],out)[1]).lower())
    def test_duplicate_and_wrong_wiring(self):
        f,_=setup_refs();_,_,ui=build_characters([(f,1)],previews=False);r=ui['references'][0]
        state={r['reference_id']:{'fingerprints':r['fingerprints'],'pictures':[{'picture':5}]}}
        out,_,_=build_characters([(f,1)],editor_state=json.dumps(state),pictures={5:'x'},previews=False)
        with self.assertRaisesRegex(ValueError,'both through'):merge_character_inputs([(5,'x')],out)
        with self.assertRaisesRegex(ValueError,'matching Request Builder'):merge_character_inputs([],[None,out[0],None])
    def test_cast_resolution_and_allowed_subjects(self):
        cast=[{'character_id':'C1','name':'Farrah','description':'black hair','refmod_visual':True,'pictures':[]}, {'character_id':'C2','name':'Kristina','description':'brown hair','refmod_visual':True,'pictures':[{'picture':3,'purpose':'outfit'}]}]
        analysis={'subjects':[{'subject':3,'character_id':'C1','source_pictures':[],'description':'woman'}, {'subject':1,'name':'Kristina','source_pictures':[]}]}
        matched,issues=resolve_cast_subjects(analysis,cast);self.assertFalse(issues);self.assertEqual(analysis['subjects'][1]['source_pictures'],[3])
        allowed=cast_allowed_subjects({1:{3},3:set(),4:set(),5:{6}},matched)
        self.assertEqual([x['subject'] for x in allowed],[1,3,5]);self.assertEqual(allowed[1]['source_pictures'],[]);self.assertTrue(allowed[1]['refmod_visual'])
        analysis['reference_contract']={'allowed_subjects':allowed}
        self.assertEqual(len(validate_cast_definitions('subject_definitions:\n<Subject 1> is Kristina.\nsummary:\ntext',analysis)),1)
    def test_plain_no_cast_unchanged(self):
        self.assertEqual(analyst_system('original',[]),'original');self.assertEqual(analyst_context('original',[]),'original');self.assertEqual(composer_system('original',{}),'original')
        self.assertEqual(cast_allowed_subjects({1:{2},2:set()},{}),[{'subject':1,'source_pictures':[2]}])
    def test_disabled_refmods_preserves_pictures(self):
        f,_=setup_refs();state={'picture_character_2':{'pictures':[{'picture':7}]}}
        out,_,_=build_characters([(f,1)],editor_state=json.dumps(state),use_refmods=False,pictures={7:'x'},previews=False)
        self.assertFalse(out[0]['active']);self.assertTrue(out[1]['active'])
    def test_saved_picture_bindings_follow_refmod_identity(self):
        f,k=setup_refs();_,_,ui=build_characters([(f,1),(k,1)],previews=False);r=ui['references'][0]
        state={r['reference_id']:{'name':'Farrah','role':'character','description':'edited','fingerprints':r['fingerprints'],'character_slot':'2','pictures':[{'picture':4}]}}
        out,_,_=build_characters([(k,1),(f,1)],editor_state=json.dumps(state),pictures={4:'x'},previews=False)
        self.assertEqual(out[1]['name'],'Farrah');self.assertEqual(out[1]['director_description'],'edited');self.assertEqual(out[1]['picture_bindings'][0]['picture'],4)

if __name__=='__main__':unittest.main()
