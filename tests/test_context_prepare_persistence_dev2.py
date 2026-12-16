"""Identity/state regression: same pixels retain explicit Picture role across inactive captures."""
import json
import unittest
import torch
from test_character_context import setup_refs
from character_dev05.context_prepare import (
    H3DirectorContextPrepare, H3DirectorContextPrepareBundle, picture_fingerprint,
)


class PersistentPictures(unittest.TestCase):
    def test_toggle_reorder_save_reload_with_refmods(self):
        a = torch.full((1, 8, 12, 3), 0.1)
        b = torch.full((1, 8, 12, 3), 0.2)
        fresh = torch.full((1, 8, 12, 3), 0.3)
        f, k = setup_refs()
        for variant in (H3DirectorContextPrepare, H3DirectorContextPrepareBundle):
            with self.subTest(variant=variant.__name__):
                def execute(state, pictures, mods):
                    kwargs = ({'ref_images_bundle': {f'ref_image_{n-1}': v for n, v in pictures.items()}}
                              if variant is H3DirectorContextPrepareBundle else
                              {f'picture_{n}': v for n, v in pictures.items()})
                    result = variant().build(editor_state=state, mods=mods, **kwargs)
                    return result['result'][0], json.loads(result['ui']['context_prepare_ui'][0])
                _, ui = execute('{"_picture_schema":2}', {1: a, 3: b}, [(f, 1), (k, 1)])
                key = ui['reference_map'][0]['reference_key']
                self.assertEqual(key, picture_fingerprint(a) + ':1')
                opts = {'target':'C2','purpose':'current outfit','retention':'partially_preserved','label':'blue jacket'}
                data = {'_picture_schema':2, '_picture_items':{key:opts}, 'picture_character_2':{'name':'Second person'}}
                state = json.dumps(data)
                active, ui = execute(state, {1:a,3:b}, [(f,1),(k,1)])
                self.assertEqual(ui['reference_map'][0]['editor_options'],opts)
                self.assertEqual(active['reference_map'][0]['character_slot'],2)
                inactive, ui = execute(state,{3:b},[(f,1)])
                self.assertFalse(any(x['reference_key']==key for x in inactive['reference_map']))
                self.assertIsNone(ui.get('migrated_items'))
                # State remains workflow-owned; reloading the same JSON is sufficient.
                reloaded = json.dumps(json.loads(state))
                returned, ui = execute(reloaded,{2:b,8:a.clone(),9:fresh},[])
                row=next(x for x in ui['reference_map'] if x['reference_key']==key)
                self.assertEqual(row['editor_options'],opts)
                self.assertEqual((row['input_slot'],row['picture'],row['character_slot']),(8,2,2))
                self.assertEqual(returned['characters'][0]['name'],'Second person')
                self.assertEqual(ui['reference_map'][-1]['editor_options']['target'],'auto')
                # A deliberate new assignment wins the next time it returns.
                data['_picture_items'][key]['target']='C1'
                data['_picture_items'][key]['purpose']='identity anchor'
                _, ui=execute(json.dumps(data),{4:a},[(k,1)])
                self.assertEqual(ui['reference_map'][0]['character_slot'],1)
                self.assertEqual(ui['reference_map'][0]['purpose'],'identity anchor')


if __name__ == '__main__':
    unittest.main()
