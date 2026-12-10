"""Continuity-only budget regression: real-sized tensors, mocked file decoding."""
import copy
import json
import unittest
from unittest.mock import patch
from PIL import Image
import torch
from test_dev15c_boundaries import START, TARGET, reference_context, recovered, nodes, NEUTRAL_FLAVOUR


def decoded(path, frame):
    return Image.new('RGB', (960,544), (frame, 0, 0)), frame


class VisionBudget(unittest.TestCase):
    def test_exact_bridge_caps_and_order(self):
        ref=reference_context()
        original=torch.rand(1,653,1529,3)
        ref['images'][1]=original
        original_copy=original.clone()
        ref['vision_sizing']=[{'source':'picture_1','from':[2208,944],'to':[1529,653],'scaled':True}]
        pins=copy.deepcopy([START,TARGET]); pins_copy=copy.deepcopy(pins)
        with patch.object(nodes,'resolve_source_path',side_effect=lambda spec:spec['source_path']), \
             patch.object(nodes,'decode_frame',side_effect=decoded), \
             patch.object(nodes,'recover_director_state',side_effect=recovered):
            r=nodes.H3DirectorContextRequestBuilderBundle().build('Aster dances.',NEUTRAL_FLAVOUR,ref,{'pin_specs':pins,'length':243})['result']
        images=r[2]; c=json.loads(r[3]); d=json.loads(r[5]); sizing=d['vision_input_scaling']
        self.assertEqual(len(images),5)
        self.assertEqual(c['picture_slots'],[1])
        self.assertEqual(c['duration_frames'],243)
        self.assertEqual(sizing['max_pixels_per_image'],1_000_000)
        self.assertEqual(sizing['max_pixels_per_boundary_image'],250_000)
        self.assertIs(images[0],original)
        self.assertTrue(torch.equal(original,original_copy))
        self.assertEqual(pins,pins_copy)
        self.assertEqual([round(float(i[0,0,0,0])*255) for i in images[1:]],[106,119,16,0])
        self.assertEqual([x['source'] for x in sizing['images']],['picture_1','start_boundary','start_narrative_boundary','target_boundary','target_narrative_boundary'])
        self.assertEqual(d['target_endpoint']['mask_free_head'],17)
        for image,entry in zip(images[1:],sizing['images'][1:]):
            self.assertLessEqual(image.shape[1]*image.shape[2],250_000)
            self.assertEqual(entry['from'],[960,544]);self.assertEqual(entry['to'],[image.shape[2],image.shape[1]])
            self.assertTrue(entry['scaled'])
        self.assertLessEqual(sum(i.shape[1]*i.shape[2] for i in images),2_000_000)
        self.assertIn('LLM image #5 is the DIRECTOR-ONLY narrative TARGET cut',r[1])
        self.assertIn('not evidence of presence',r[1])
        self.assertIn('Current bindings govern Subject IDs',r[0])
        self.assertEqual(c['prompt_policy_version'],'0.7.0-dev15d-continuity-budget')

    def test_manual_picture_and_single_preview_caps(self):
        source=torch.rand(1,944,2208,3)
        with patch.object(nodes,'resolve_source_path',side_effect=lambda spec:spec['source_path']), \
             patch.object(nodes,'decode_frame',side_effect=decoded), \
             patch.object(nodes,'recover_director_state',side_effect=recovered):
            for pins in ([START],[TARGET],[]):
                r=nodes.H3DirectorRequestBuilder().build('Aster dances.',5.2,NEUTRAL_FLAVOUR,pin_specs=pins,picture_1=source)['result']
                self.assertEqual(json.loads(r[3])['picture_slots'],[1])
                self.assertEqual(tuple(source.shape),(1,944,2208,3))
                self.assertGreater(r[2][0].shape[1]*r[2][0].shape[2],250_000)
                self.assertLessEqual(r[2][0].shape[1]*r[2][0].shape[2],1_000_000)
                self.assertEqual(len(r[2]),3 if pins else 1)
                for img in r[2][1:]: self.assertLessEqual(img.shape[1]*img.shape[2],250_000)

    def test_small_boundary_unchanged(self):
        image=torch.rand(1,200,300,3)
        out,info=nodes._limit_vision_image(image,nodes.BOUNDARY_VISION_MAX_PIXELS)
        self.assertIs(out,image);self.assertFalse(info['scaled'])

if __name__=='__main__': unittest.main()
