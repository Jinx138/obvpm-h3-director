"""dev15a regressions; no GPU or LLM, synthetic neutral scene fixtures."""
import copy
import importlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from fixture_flavour import NEUTRAL_FLAVOUR
from test_rc18_dialogue_authority import NAME, nodes, analyst, context, h3
from test_v066_external_skills import skills

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
ac = importlib.import_module(NAME+'.audio_context')
ROOT = Path(nodes.__file__).resolve().parent


def item(at=0, length=243, track='A1', **kw):
    return dict(at=at, len=length, track=track, file='private_track_name.wav', mode='exact', **kw)


def track(*items, root=0, empty='free'):
    return {'place':'track','kind':'pinned_audio','tracks':['A1','A2'],
            'items':list(items),'root_at':root,'empty':empty,'video_track':'V1'}


def pin(side, base, delivered=209, head=34, tail=0, take='tail', window=39, cut=0):
    # source_start is intentionally the delivered-coordinate preview, as
    # produced by H3MCtxPinSpec, not the native raw coordinate.
    return {'place':side,'source_kind':'clip','tl_raw0':base,'tl_file0':base+head,
            'source':{'meta':{'delivered_frames':delivered,'pinned_head_frames':head,
                              'pinned_tail_frames':tail}},
            'source_start':max(0,delivered-window) if take=='tail' else 0,
            'source_frames':window,'take_from':take,'take_from_frame':cut,
            'requested_window':window,'mode':'masked'}


class Metadata(unittest.TestCase):
    def test_root_full(self):
        c=ac.timeline_audio_context([track(item())],243)
        self.assertEqual(c['raw_window_frames'],[0,243]); self.assertEqual(c['coverage'],'full')
        self.assertEqual(c['media_coverage'],'full'); self.assertEqual(c['tracks'],['A1'])
        self.assertFalse(c['acoustic_analysis']); self.assertEqual(c['content_type'],'unknown')
        self.assertNotIn('private_track_name',json.dumps(c))

    def test_offset_root_partial_and_union(self):
        c=ac.timeline_audio_context([track(item(100,50),item(130,70,'A2'),root=120)],124)
        self.assertEqual(c['raw_window_frames'],[120,244]); self.assertEqual(c['coverage'],'partial')
        self.assertEqual(c['media_spans_in_take_frames'],[[0,80]])
        self.assertEqual(c['tracks'],['A1','A2'])

    def test_root_outside_and_exact_boundaries(self):
        for it in (item(0,120),item(244,20),item(500,100)):
            self.assertIsNone(ac.timeline_audio_context([track(it,root=120)],124))

    def test_silence_never_inferred_as_music(self):
        for spec in (track({'at':0,'len':243,'silence':True,'track':'A1'}),track(empty='silent')):
            c=ac.timeline_audio_context([spec],243)
            self.assertEqual(c['coverage'],'full'); self.assertEqual(c['media_coverage'],'none')
            self.assertEqual(c['content_type'],'silence_only'); self.assertEqual(c['tracks'],[])
        c=ac.timeline_audio_context([track(item(0,50),empty='silent')],243)
        self.assertEqual(c['coverage'],'full'); self.assertEqual(c['media_coverage'],'partial')

    def test_extend_uses_raw_not_delivered_preview(self):
        p=pin('before',100)
        c=ac.timeline_audio_context([p,track(item(300,300),root=None)],243)
        self.assertEqual(c['raw_window_frames'],[304,547]); self.assertEqual(c['considered_from_frame'],39)
        self.assertEqual(c['media_coverage'],'full'); self.assertEqual(c['media_spans_in_take_frames'],[[39,243]])
        self.assertIsNone(ac.timeline_audio_context([p,track(item(304,39),root=None)],243))

    def test_prepend_and_bridge(self):
        after=pin('after',508,delivered=243,head=0,take='head')
        before=pin('before',100)
        for pins in ([after],[before,after]):
            c=ac.timeline_audio_context(pins+[track(item(320,100),root=None)],243)
            self.assertEqual(c['raw_window_frames'],[304,547])
            self.assertEqual(c['media_spans_in_take_frames'],[[39 if len(pins)==2 else 16,116]])
        # Native chooses departing anchor when the bridge sides disagree.
        after['tl_raw0']=600
        self.assertEqual(ac.timeline_audio_context([before,after,track(item(320,100),root=None)],243)['raw_window_frames'],[304,547])

    def test_cut_and_crossing_into_pinned_head(self):
        p=pin('before',100,delivered=209,head=34,take='at_frame',cut=5,window=39)
        c=ac.timeline_audio_context([p,track(item(139,200),root=None)],243)
        self.assertEqual(c['raw_window_frames'],[100,343]); self.assertEqual(c['media_coverage'],'partial')

    def test_unknown_not_falsely_active(self):
        for pins in ([track(item(),root=None)], [pin('before',100,window=300),track(item())],
                     [{'place':'before','source_kind':'clip_pixels','tl_file0':0},track(item())],
                     [dict(pin('before',100),tl_raw0=None),track(item())],
                     [pin('before',100),pin('before',200),track(item())],
                     [track({'file':'x','at':0,'len':'bad'})]):
            c=ac.timeline_audio_context(pins,243)
            self.assertEqual(c['coverage'],'unknown'); self.assertNotIn('media_coverage',c)
        self.assertEqual(ac.timeline_audio_context([track(item())],None)['coverage'],'unknown')

    def test_no_audio_for_overlay_or_empty_free(self):
        for specs in (None,[],[track()], [{'place':'track','kind':'future_audio','items':[item()]}]):
            self.assertIsNone(ac.timeline_audio_context(specs,243))
        self.assertEqual(ac.timeline_audio_context([{'place':'track','kind':'take_sound','clip':'x'}],243)['source'],'timeline_take_sound')

    def test_legacy_track_and_muted_export_item(self):
        t=track(item(mute=True)); t['track']='A1'; t['items'][0].pop('track')
        # Item mute affects export, not the audio given to H3 in 0.6.0.
        self.assertEqual(ac.timeline_audio_context(t,243)['tracks'],['A1'])
        # Apply Pins uses first track spec, not the union of separate specs.
        self.assertIsNone(ac.timeline_audio_context([track(),track(item())],243))

    def test_limit_prompt_growth_and_do_not_mutate(self):
        t=track(*(item(i*3,1) for i in range(50))); orig=copy.deepcopy(t)
        c=ac.timeline_audio_context([t],243)
        self.assertTrue(c['spans_truncated']);self.assertEqual(len(c['media_spans_in_take_frames']),12)
        self.assertEqual(t,orig);self.assertEqual(c['coverage'],'partial')


class Pipeline(unittest.TestCase):
    def build(self,direction,pins=None):
        ref={'schema':'h3_director_reference_context','schema_version':1,
             'images':{},'reference_map':[],'characters':[]}
        return nodes.H3DirectorContextRequestBuilderBundle().build(direction,NEUTRAL_FLAVOUR,ref,
                 {'length':243,'pin_specs':pins,'sequence':'ignored','hunting':False})['result']

    def compose(self,r):
        analysis={'asset_analysis':[],'subjects':[],'intent':{'sound_plan':'Supplied music, role set by Direction.',
                  'dominant_action':'Two adults dance.','speech_request':{'mode':'none','required':False,'utterances':[]}}}
        return nodes.H3DirectorAnalysisCompose().compose_request(json.dumps(analysis),r[3])['result']

    def test_both_passes_receive_identical_metadata(self):
        for direction in ('Two adults dance to the input music.',
                          'The scene is accompanied by background music.',
                          'Two adults listen to the radio.',
                          'Two adults walk through the park.'):
            r=self.build(direction,[track(item())]); c=json.loads(r[3]); comp=self.compose(r)
            info=c['audio_context']; raw=json.dumps(info,ensure_ascii=False,separators=(',',':'))
            self.assertIn(raw,r[1]); self.assertIn(raw,comp[1]); self.assertEqual(json.loads(comp[3])['audio_context'],info)
            self.assertIn(direction,r[1]); self.assertIn(direction,comp[1]); self.assertNotIn('private_track_name',r[1]+comp[1])
            self.assertNotIn('<Audio 1>',r[0]+r[1]+comp[0]+comp[1]); self.assertNotIn('{{words}}',r[0]+comp[0])

    def test_vanilla_and_no_overlap_have_no_context(self):
        r=nodes.H3DirectorRequestBuilder().build('Create a minimal techno soundtrack.',5.2,NEUTRAL_FLAVOUR)['result']
        for r in (r,self.build('A quiet scene.',[track(item(300,100))]),self.build('Quiet scene.',None)):
            self.assertNotIn('audio_context',json.loads(r[3])); self.assertNotIn('CURRENT AUDIO CONTEXT',r[1]+self.compose(r)[1])

    def test_legacy_manual_builder_with_length(self):
        r=nodes.H3DirectorRequestBuilder().build('A dance.',5.2,NEUTRAL_FLAVOUR,pin_specs=[track(item())],length=243)['result']
        self.assertEqual(json.loads(r[3])['audio_context']['media_coverage'],'full')

    def test_continuity_both_passes(self):
        for operation, pins in [('extend',[pin('before',100)]),('prepend',[pin('after',508,delivered=243,head=0,take='head')]),('bridge',[pin('before',100),pin('after',508,delivered=243,head=0,take='head')])]:
            # Media endpoint loading is a separate already-tested contract.
            with patch.object(nodes.H3DirectorRequestBuilder,'_load_endpoint',return_value=(None,None)):
                r=self.build('A dance to the supplied track.',pins+[track(item(300,400),root=None)])
            ctx=json.loads(r[3]); self.assertEqual(ctx['operation'],operation)
            self.assertEqual(ctx['audio_context']['raw_window_frames'],[304,547])
            self.assertIn('CURRENT AUDIO CONTEXT',self.compose(r)[1])

    def test_roles_and_version_guidance(self):
        for op in ('new','extend','prepend','bridge'):
            a=skills.compose_system(NEUTRAL_FLAVOUR,'analyst',op)
            c=skills.compose_system(NEUTRAL_FLAVOUR,'composer',op)
            for needle in ('User Direction takes precedence','diegetic','audience-only','Unknown supplied audio stays neutral','slow movement from cinematic slow motion','unheard details and lyrics'):
                self.assertIn(needle,a)
            for needle in ('diegetic music','audience-only accompaniment','new score','numbered reference labels','scheduled holds'):
                self.assertIn(needle,c)
            self.assertEqual(skills.manifest(NEUTRAL_FLAVOUR,'analyst',op)['skill_pack_version'],'0.7.0-dev15d-continuity-budget')

    def test_verbatim_dialogue_unchanged(self):
        _,_,normalized,ctx,_=nodes.H3DirectorAnalysisCompose().compose_request(json.dumps(analyst()),context())['result']
        result=nodes.H3DirectorResponseValidator().validate(h3(marked=True),normalized,ctx)
        self.assertTrue(result[3].startswith('PASS'),result[3])
        self.assertIn('<d>[English] What is that?</d>',result[1])




if __name__=='__main__':unittest.main()
