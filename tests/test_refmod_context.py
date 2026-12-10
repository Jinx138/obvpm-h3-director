import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from refmod_context import H3DirectorRefModContext, inspect_stack

import torch
from PIL import Image
from safetensors.torch import save_file


def mod(name, kind='video', concept='identity', description=None, v=1., **kwargs):
    if description is None: description = name.split('_')[0] + ', adult character'
    return SimpleNamespace(name=name,kind=kind,concept_type=concept,description=description,
        latent=torch.full((1,32,2,4) if kind=='audio' else (1,24,2,4,4), v),
        latent_h=4,latent_w=4,latent_t=2,token_count=8,**kwargs)


def jpeg():
    b=io.BytesIO();Image.new('RGB',(500,400),'red').save(b,'JPEG');return b.getvalue()


class TestRefmod(unittest.TestCase):
    def test_stack_and_copies(self):
        f=mod('Farrah_Visual',enc_frames={f'enc_{i}':jpeg() for i in range(10)})
        a=mod('Farrah_Audio','audio','voice')
        k=mod('Kristina_Visual')
        stack=[(f,1.),(f,.5),(a,1.),(k,1.)]
        res=H3DirectorRefModContext().build(mods=stack)
        out,c,s=res['result'];self.assertIs(out,stack);self.assertEqual(len(c['references']),2)
        ui=json.loads(res['ui']['refmod_context_ui'][0]);r=ui['references'][0]
        self.assertEqual(r['members'][0]['copies'],2);self.assertEqual(r['preview_count'],10);self.assertEqual(len(r['previews']),8)
        self.assertTrue(c['references'][0]['voice_reference']);self.assertEqual(c['references'][0]['director_description'],'Farrah, adult character')
        self.assertNotIn('previews',c['references'][0]);self.assertEqual(r['stack_tokens'],24)
    def test_visual_first_preserves_rows_and_weights(self):
        f=mod('F_Visual'); a=mod('F_Audio','audio','voice'); k=mod('K_Visual'); b=mod('K_Audio','audio','voice')
        stack=[(f,1),(a,.5),(k,1),(k,.25),(b,.75)]
        out,c,status=H3DirectorRefModContext().build(mods=stack,stack_order='visual_first')['result']
        self.assertEqual([id(r) for r in out],[id(stack[i]) for i in (0,2,3,1,4)])
        self.assertEqual(c['stack_order'],'visual_first');self.assertIn('03 | K_Visual',status)
        self.assertEqual([r['name'] for r in c['references']],['F','K'])
        self.assertIs(H3DirectorRefModContext().build(mods=stack)['result'][0],stack)
    def test_sort_disabled_semantics_and_combined_av(self):
        f=mod('F_Visual',audio_latent=torch.ones(1),ref_audio_t=3);a=mod('A_Audio','audio','voice')
        stack=[(a,1),(f,.6)]
        out,c,status=H3DirectorRefModContext().build(False,mods=stack,stack_order='visual_first')['result']
        self.assertIs(out[0],stack[1]);self.assertFalse(c['enabled']);self.assertIn('Combined AV',status)
    def test_bad_stack_not_reordered(self):
        stack=[('bad',1),(mod('F'),1)]
        out,c,status=H3DirectorRefModContext().build(mods=stack,stack_order='visual_first')['result']
        self.assertIs(out,stack);self.assertEqual(c['stack_order'],'original')
    def test_clean_initial_name(self):
        c,_,_=inspect_stack([(mod('Kristina_RefMod_Visual'),1)],with_previews=False)
        self.assertEqual(c['references'][0]['name'],'Kristina')
    def test_pairing_is_info_not_warning(self):
        f=mod('Kristina_Visual',enc_frames={'enc_0':jpeg()})
        a=mod('Kristina_Audio','audio','voice')
        c,status,ui=inspect_stack([(f,1),(a,1)])
        self.assertTrue(status.startswith('READY WITH WARNINGS |'))
        self.assertEqual(len(c['warnings']),1)
        self.assertIn('Audio RefMods active',c['warnings'][0])
        self.assertIn('pairing inferred', ' '.join(c['info']))

    def test_audio_warning_nonblocking(self):
        v=mod('A_Visual',enc_frames={'enc_0':jpeg()}); a=mod('A_Audio','audio','voice')
        stack=[(v,1),(a,.01)]
        out,c,status=H3DirectorRefModContext().build(mods=stack)['result']
        self.assertIs(out,stack);self.assertTrue(c['ready']);self.assertIn('AUDIO REFMODS ACTIVE',status)
        self.assertIn('Setting audio weights to 0',status)
        self.assertTrue(c['references'][0]['audio_active'])
        _,_,ui=inspect_stack([(v,1),(a,0)])
        self.assertEqual(ui['audio_warning'],'')
        c,status,ui=inspect_stack(stack,enabled=False)
        self.assertFalse(c['enabled']);self.assertIn('AUDIO REFMODS ACTIVE',status);self.assertTrue(ui['audio_warning'])

    def test_combined_audio_warning(self):
        v=mod('AV',audio_latent=torch.ones(1),ref_audio_t=3)
        c,status,ui=inspect_stack([(v,1)],with_previews=False)
        self.assertTrue(c['references'][0]['audio_active']);self.assertTrue(ui['audio_warning'])
        self.assertIn('Audio RefMods active (AV)',status)

    def test_disabled_passthrough(self):
        stack=[(mod('A'),1.)];r=H3DirectorRefModContext().build(False,mods=stack)
        self.assertIs(r['result'][0],stack);self.assertFalse(r['result'][1]['enabled']);self.assertEqual(r['result'][1]['references'],[])
    def test_overrides_stable_on_reorder_and_voice_toggle(self):
        f=mod('Farrah_Visual');a=mod('Farrah_Audio','audio','voice');k=mod('Kristina')
        _,_,ui=inspect_stack([(f,1),(a,1),(k,1)],with_previews=False)
        r=ui['references'][0];state=json.dumps({r['reference_id']:{'description':'Edited','name':'F','role':'character','fingerprints':r['fingerprints']}})
        c,_,_=inspect_stack([(k,1),(f,.5)],editor_state=state,with_previews=False)
        self.assertEqual(c['references'][1]['director_description'],'Edited');self.assertFalse(c['references'][1]['audio_active'])
        c,_,_=inspect_stack([(mod('Farrah_Visual',v=2.),1)],editor_state=state,with_previews=False)
        self.assertNotEqual(c['references'][0]['director_description'],'Edited');self.assertIn('changed reference data',' '.join(c['warnings']))
    def test_collisions(self):
        c,_,_=inspect_stack([(mod('A',v=1),1),(mod('A',v=2),1),(mod('A_Audio','audio','voice'),1)],with_previews=False)
        self.assertEqual(len(c['references']),3);self.assertEqual(len({r['reference_id'] for r in c['references']}),3)
        self.assertIn('kept separate',' '.join(c['warnings']))
    def test_empty_and_malformed(self):
        c,_,_=inspect_stack([],editor_state='broken');self.assertTrue(c['ready']);self.assertFalse(c['references'])
        c,_,_=inspect_stack([('bad',1)]);self.assertFalse(c['ready']);self.assertTrue(c['errors'])
    def test_zero_and_hint(self):
        c,_,_=inspect_stack([(mod('A',description=''),1),(mod('B'),0)],prompt_hint='identity: A',with_previews=False)
        self.assertEqual(len(c['references']),1);self.assertEqual(c['references'][0]['director_description'],'identity: A')
        c,_,_=inspect_stack([(mod('A',description=''),1),(mod('B',description=''),1)],prompt_hint='ambiguous',with_previews=False)
        self.assertTrue(all(not r['director_description'] for r in c['references']))
    def test_bundle_path_and_disk_preview(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'refmods';root.mkdir();path=root/'A.safetensors'
            meta={'kind':'bundle','members':[{'kind':'video','enc_times':[0]},{'kind':'audio'}]}
            save_file({'enc_0':torch.tensor(list(jpeg()),dtype=torch.uint8)},str(path),metadata={'refmod':json.dumps(meta)})
            previous=sys.modules.get('folder_paths');sys.modules['folder_paths']=SimpleNamespace(models_dir=d,get_folder_paths=lambda _: [str(root)])
            try:
                c,_,ui=inspect_stack([(mod('A_Visual',path=str(path),bundle_index=0),1),(mod('A_Audio','audio','voice',path=str(path),bundle_index=1),1)])
                self.assertEqual(len(c['references']),1);self.assertEqual(ui['references'][0]['preview_count'],1)
            finally:
                if previous is None:del sys.modules['folder_paths']
                else:sys.modules['folder_paths']=previous
    def test_missing_preview_is_nonfatal(self):
        c,_,_=inspect_stack([(mod('A'),1)]);self.assertTrue(c['ready']);self.assertIn('no embedded JPEG',' '.join(c['warnings']))

if __name__=='__main__':unittest.main()
