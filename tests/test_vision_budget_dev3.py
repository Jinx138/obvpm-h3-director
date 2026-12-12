"""Neutral regressions for optional client-side vision pixel caps."""
import json
import unittest
from unittest.mock import patch
import torch
from test_dev15c_boundaries import START, TARGET, recovered, nodes, NEUTRAL_FLAVOUR
from test_dev15d_budget import decoded
from test_context_prepare import build_context, scale_picture, H3DirectorContextPrepare
from character_dev05.context_prepare import H3DirectorContextPrepareBundle
from character_dev05.vision_budget import normalize_vision_budget, H3DirectorVisionBudget, limit_vision_image


class VisionBudgetDev3(unittest.TestCase):
    def test_default_and_optional_socket(self):
        self.assertEqual(normalize_vision_budget(), {'picture_max_pixels':1000000,'boundary_max_pixels':250000})
        for cls in (H3DirectorContextPrepare,H3DirectorContextPrepareBundle):
            self.assertIn('vision_budget',cls.INPUT_TYPES()['optional'])
        self.assertEqual(H3DirectorVisionBudget().build(0,0)[0],{'picture_max_pixels':0,'boundary_max_pixels':0})

    def test_invalid_budget_rejected(self):
        for invalid in ({}, {'picture_max_pixels':-1,'boundary_max_pixels':0},
                        {'picture_max_pixels':True,'boundary_max_pixels':0},
                        {'picture_max_pixels':0,'boundary_max_pixels':16000001},
                        {'picture_max_pixels':.5,'boundary_max_pixels':0}):
            with self.assertRaises(ValueError):normalize_vision_budget(invalid)

    def test_cap_off_and_source_immutable(self):
        source=torch.rand(1,1000,1200,3);saved=source.clone()
        p,_,_=build_context(pictures={7:source},previews=False,vision_budget={'picture_max_pixels':0,'boundary_max_pixels':0})
        self.assertIs(p['images'][1],source)
        self.assertTrue(torch.equal(source,saved))
        self.assertFalse(p['vision_sizing'][0]['scaled'])
        p,_,_=build_context(pictures={7:source},previews=False,vision_budget={'picture_max_pixels':500000,'boundary_max_pixels':250000})
        self.assertLessEqual(p['images'][1].shape[1]*p['images'][1].shape[2],500000)
        self.assertTrue(torch.equal(source,saved))
        self.assertEqual(p['reference_map'][0]['picture'],1)

    def test_custom_boundaries_end_to_end(self):
        source=torch.rand(1,700,1100,3)
        b={'picture_max_pixels':400000,'boundary_max_pixels':400000}
        p,_,_=build_context(pictures={7:source},previews=False,vision_budget=b)
        with patch.object(nodes,'resolve_source_path',side_effect=lambda spec:spec['source_path']), \
             patch.object(nodes,'decode_frame',side_effect=decoded), \
             patch.object(nodes,'recover_director_state',side_effect=recovered):
            r=nodes.H3DirectorContextRequestBuilderBundle().build('Aster walks through a gallery.',NEUTRAL_FLAVOUR,p,{'pin_specs':[START,TARGET],'length':192})['result']
        c=json.loads(r[3]);info=c['continuity']['vision_input_scaling']
        self.assertEqual(info['max_pixels_per_image'],400000)
        self.assertEqual(info['max_pixels_per_boundary_image'],400000)
        self.assertEqual(len(r[2]),5)
        self.assertIs(r[2][0],p['images'][1])
        for x in r[2]:self.assertLessEqual(x.shape[1]*x.shape[2],400000)
        self.assertEqual([round(float(i[0,0,0,0])*255) for i in r[2][1:]],[106,119,16,0])

    def test_extreme_aspect_ratio(self):
        x=torch.zeros(1,1,100,3)
        y,info=limit_vision_image(x,4)
        self.assertLessEqual(y.shape[1]*y.shape[2],4)
        self.assertEqual(info['to'],[4,1])

    def test_no_upscale_and_batch_guard(self):
        x=torch.zeros(1,10,20,3)
        self.assertIs(scale_picture(x,0)[0],x)
        self.assertIs(scale_picture(x,1000000)[0],x)
        with self.assertRaisesRegex(ValueError,'not a batch'):scale_picture(torch.zeros(2,10,20,3),0)
