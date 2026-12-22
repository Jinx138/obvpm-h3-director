"""Final v0.7.3 regression: exact quoted text, flexible vocal segmentation,
project-owned history and queued project proof. Synthetic fixtures only.
"""
import json
from importlib import import_module
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_rc18_dialogue_authority import NAME, nodes, analyst, context, h3

authority = import_module(NAME + '.dialogue_authority')
resolution = import_module(NAME + '.speaker_resolution')
store = import_module(NAME + '.project_history')
DIRECTION = 'Medium close-up, illuminated Aster sings: "First part, next part, last part...". Light fades.'
WORDS = 'First part, next part, last part...'
OLD = '<Subject 1> asks, <d>[English] What is that?</d> <Subject 2> answers, <d>[English] A small planet.</d>'
SEGMENTS = '<Subject 1> (S1) sings, <d>[English] First part,</d> <Subject 1> (S1) sings, <d>[English] next part,</d> <Subject 1> (S1) sings, <d>[English] last part...</d>'


class Segmentation(unittest.TestCase):
    def composed(self, direction=DIRECTION):
        a = analyst()
        a['subjects'][0]['name'] = 'Aster_24'
        a['asset_analysis'][0]['label'] = 'Aster_24'
        a['subjects'][0]['description'] = 'Singer with dark hair'
        a['performance_tracks'] = [{'actor_id': 'C1', 'reference_subject': 1, 'identity': 'Aster_24'}]
        a['intent']['speech_request'] = {'mode': 'preserve', 'required': True,
                                         'utterances': [{'speaker': 'C1', 'text': WORDS}]}
        return nodes.H3DirectorAnalysisCompose().compose_request(json.dumps(a), context(direction))['result']

    def test_staged_speaker(self):
        self.assertEqual(authority.extract_user_dialogue(DIRECTION), ['Aster: '+WORDS])
        # User-owned explicit attribution must defeat a contradictory Analyst.
        req = authority.authoritative_speech_request(DIRECTION, {'mode':'preserve','utterances':['Bryn: '+WORDS]})
        self.assertEqual(req['utterances'], ['Aster: '+WORDS])
        self.assertEqual(authority.extract_user_dialogue('Wide shot, the man in the green shirt says "Hi."'), ['the man in the green shirt: Hi.'])

    def test_split_preserves_original_authority(self):
        _, _, normalized, stamped, _ = self.composed()
        request = json.loads(normalized)['intent']['speech_request']
        self.assertEqual(request['utterances'], ['Aster: '+WORDS])
        out = nodes.H3DirectorResponseValidator().validate(h3().replace(OLD, SEGMENTS), normalized, stamped)
        self.assertTrue(out[3].startswith('PASS'), out[3])
        self.assertIn(SEGMENTS, out[1])

    def test_split_rejects_bad_content_and_sources(self):
        _, _, normalized, stamped, _ = self.composed()
        bad = [SEGMENTS.replace('next part,', 'another part,'),
               SEGMENTS.replace('next part,', 'next part'),
               SEGMENTS.replace('next part,', 'last part...'),
               SEGMENTS.replace('<Subject 1> (S1) sings, <d>[English] next', '<Subject 2> (S2) sings, <d>[English] next'),
               SEGMENTS.replace('(S1) sings, <d>[English] next', '(S2) sings, <d>[English] next'),
               SEGMENTS.replace('[English] next', '[German] next'),
               SEGMENTS.replace('<Subject 1> (S1) sings, <d>[English] next part,</d> ', ''),
               SEGMENTS + ' <Subject 1> (S1) sings, <d>[English] last part...</d>',
               SEGMENTS.replace('<Subject 1> (S1) sings, <d>[English] next', '<Subject 1> pauses. An unseen person (S1) sings, <d>[English] next')]
        for item in bad:
            with self.subTest(item=item):
                out = nodes.H3DirectorResponseValidator().validate(h3().replace(OLD,item), normalized, stamped)
                self.assertTrue(out[3].startswith('FAIL'), out[3])

    def test_distinct_quotations_not_merged(self):
        _, _, norm, ctx, _ = self.composed('Aster says "First part," Aster says "next part, last part..."')
        merged = '<Subject 1> (S1) sings, <d>[English] '+WORDS+'</d>'
        result = nodes.H3DirectorResponseValidator().validate(h3().replace(OLD,merged),norm,ctx)
        self.assertTrue(result[3].startswith('FAIL'),result[3])

    def test_numeric_alias_is_unique(self):
        a=analyst();a['subjects'][0]['name']='Aster_24';a['asset_analysis'][0]['label']='Aster_24';a['subjects'][0]['description']='Singer with dark hair'
        self.assertEqual(resolution._delivery_speaker_subject('Aster',a),1)
        a['subjects'][1]['name']='Aster_25';a['asset_analysis'][1]['label']='Aster_25';a['subjects'][1]['description']='Singer with short hair'
        self.assertIsNone(resolution._delivery_speaker_subject('Aster',a))


class ProjectHistory(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.a=self.create('Alpha','a'*32);self.b=self.create('Beta','b'*32)
    def create(self,folder,id):
        path=self.root/folder;path.mkdir(parents=True)
        (path/'project.json').write_text(json.dumps({'obvpm_project':1,'id':id}))
        return {'id':id,'folder':folder}
    def pair(self,d): return {'direction':d,'reference_roles':''}
    def prompt(self,p): return {'14':{'class_type':'H3Timeline (obvpm)','inputs':{'sequence':json.dumps({'project':p})}}}
    def test_project_isolation_persistence_move(self):
        self.assertEqual(store.operate(self.root,self.a)['entries'],[])
        store.operate(self.root,self.a,'append',self.pair('A1'))
        store.operate(self.root,self.b,'append',self.pair('B1'))
        store.operate(self.root,self.a,'append',self.pair('A2'))
        store.operate(self.root,self.a,'append',self.pair('A1'))
        self.assertEqual(store.operate(self.root,self.a)['entries'],[self.pair('A2'),self.pair('A1')])
        self.assertEqual(store.operate(self.root,self.b)['entries'],[self.pair('B1')])
        (self.root/'Alpha').rename(self.root/'Renamed')
        self.a['folder']='Renamed'
        self.assertEqual(store.operate(self.root,self.a)['entries'][-1],self.pair('A1'))
    def test_cas_and_delete(self):
        read=store.operate(self.root,self.a)
        updated=store.operate(self.root,self.a,'replace',[self.pair('A')],read['revision'])
        store.operate(self.root,self.a,'append',self.pair('new execution'))
        with self.assertRaises(store.RevisionConflict):
            store.operate(self.root,self.a,'replace',[],updated['revision'])
        current=store.operate(self.root,self.a)
        self.assertEqual(len(current['entries']),2)
        self.assertEqual(store.operate(self.root,self.a,'replace',[],current['revision'])['entries'],[])
    def test_no_wrong_id_or_traversal_or_corrupt_overwrite(self):
        for pointer in ({**self.a,'id':self.b['id']},{**self.a,'folder':'../Alpha'},{**self.a,'folder':str(self.root/'Alpha')}):
            with self.assertRaises((ValueError,OSError)):store.operate(self.root,pointer,'append',self.pair('bad'))
        file=self.root/'Alpha'/store.FILE;file.write_text('broken')
        with self.assertRaises(ValueError):store.operate(self.root,self.a,'append',self.pair('bad'))
        self.assertEqual(file.read_text(),'broken')
    def test_queued_identity_not_live(self):
        with patch.object(store,'output_root',return_value=self.root):
            result=store.record_execution(self.prompt(self.a),self.pair('queued A'))
            self.assertTrue(result['stored']);self.assertEqual(result['project_id'],self.a['id'])
            self.assertFalse(store.record_execution({},self.pair('unknown'))['stored'])
            both={**self.prompt(self.a),'15':self.prompt(self.b)['14']}
            self.assertFalse(store.record_execution(both,self.pair('ambiguous'))['stored'])
        self.assertEqual(store.operate(self.root,self.b)['entries'],[])
        self.assertEqual(store.operate(self.root,self.a)['entries'],[self.pair('queued A')])
    def test_limit_and_no_empty_append(self):
        with self.assertRaises(ValueError):store.operate(self.root,self.a,'replace',[self.pair('x')]*101,0)
        self.assertEqual(store.operate(self.root,self.a,'append',self.pair(''))['revision'],0)
        store.operate(self.root,self.a,'replace',[self.pair(str(i)) for i in range(100)],0)
        data=store.operate(self.root,self.a,'append',self.pair('new'))
        self.assertEqual(len(data['entries']),100);self.assertEqual(data['entries'][0],self.pair('1'))

if __name__=='__main__':unittest.main()
