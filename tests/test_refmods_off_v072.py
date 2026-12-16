"""Effective context excludes disabled RefMods; native stack and saved state survive."""
import json
import unittest
import torch
from test_refmod_context import mod, jpeg
from test_character_context import setup_refs
from character_dev05.context_prepare import H3DirectorContextPrepare, H3DirectorContextPrepareBundle, picture_fingerprint

class RefModsOff(unittest.TestCase):
    def test_manual_and_bundle_off_on_reload(self):
        pic = torch.full((1, 8, 12, 3), .25)
        visual = mod('Example_Visual', enc_frames={'enc_0': jpeg()})
        audio = mod('Example_Audio', 'audio', 'voice')
        stack = [(visual, .75), (audio, .2)]
        original = visual.latent.clone()
        for variant in (H3DirectorContextPrepare, H3DirectorContextPrepareBundle):
            for pictures in (False, True):
                with self.subTest(variant=variant.__name__, pictures=pictures):
                    def run(enabled, state, mods):
                        kwargs = ({'ref_images_bundle': {'ref_image_0': pic} if pictures else {}}
                                  if variant is H3DirectorContextPrepareBundle else
                                  {'picture_1': pic} if pictures else {})
                        r = variant().build(use_refmods=enabled, editor_state=state, mods=mods, **kwargs)
                        return r['result'][0], r['result'][1], json.loads(r['ui']['context_prepare_ui'][0])
                    _, _, ui = run(True, '{"_picture_schema":2}', stack)
                    ref = next(x for x in ui['references'] if not x.get('picture_only'))
                    self.assertTrue(ref['previews'])
                    state = json.dumps({'_picture_schema':2, '_picture_items':{picture_fingerprint(pic)+':1': {'target':'C1','purpose':'identity anchor'}},
                                        'picture_character_1':{'name':'Picture identity'}, ref['reference_id']:{'fingerprints':ref['fingerprints'], 'character_slot':'1', 'name':'Ref identity'}})
                    on, _, on_ui = run(True, state, stack)
                    self.assertEqual(on['characters'][0]['name'], 'Ref identity')
                    off, status, off_ui = run(False, state, stack)
                    self.assertFalse(off_ui['enabled'])
                    self.assertTrue(all(x['picture_only'] for x in off_ui['references']))
                    self.assertFalse(any(x.get('previews') for x in off_ui['references']))
                    self.assertTrue(off_ui['audio_warning'])
                    self.assertIn('still active in the generation stack', status)
                    self.assertEqual(len(off['characters']), int(pictures))
                    self.assertEqual(len(off_ui['reference_map']), int(pictures))
                    if pictures:
                        self.assertEqual(off['characters'][0]['name'],'Picture identity')
                        self.assertFalse(off['characters'][0]['refmod_visual'])
                        self.assertTrue(off_ui['reference_map'][0]['preview'])
                        self.assertEqual(off_ui['reference_map'][0]['picture'],1)
                    # No difference from a Picture-only run except stack diagnostics.
                    plain, _, plain_ui = run(False, state, [])
                    self.assertEqual(off['characters'],plain['characters'])
                    self.assertEqual(off_ui['reference_map'],plain_ui['reference_map'])
                    back, _, back_ui = run(True, json.dumps(json.loads(state)), stack)
                    self.assertEqual(back['characters'],on['characters'])
                    self.assertEqual(back_ui['reference_map'],on_ui['reference_map'])
                    self.assertEqual(stack,[(visual,.75),(audio,.2)])
                    self.assertTrue(torch.equal(visual.latent,original))
