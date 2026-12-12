"""PR #3 adaptation: mock HTTP transport, data contracts, workflow, guards."""
import base64, io, json, os, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch
import numpy as np
import torch
from PIL import Image
from test_release_rc1 import pkg, ROOT, NEUTRAL_FLAVOUR, build_context
from release_rc1 import openai_generate as og
from release_rc1.nodes import H3DirectorRequestBuilder, H3DirectorContextRequestBuilderBundle

class Handler(BaseHTTPRequestHandler):
    seen=[];reply={};status=200;location=None
    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        type(self).seen.append((self.path,dict(self.headers),data))
        self.send_response(type(self).status)
        if type(self).location:self.send_header('Location',type(self).location)
        self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(type(self).reply).encode())
    def log_message(self,*a):pass

class Generate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=HTTPServer(('127.0.0.1',0),Handler);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start();cls.origin=f'http://127.0.0.1:{cls.server.server_port}';cls.base=cls.origin+'/v1'
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def setUp(self):Handler.seen.clear();Handler.reply={'choices':[{'message':{'content':'answer','reasoning_content':'reason'}}]};Handler.status=200;Handler.location=None
    def run_node(self,**kw):
        args=dict(system=['SYS'],prompt=['PROMPT'],base_url=[self.base],model=['m'],api_key_env=[''],max_tokens=[100],temperature=[.45],seed=[42],timeout_seconds=[30]);args.update(kw);return og.H3DirectorOpenAIGenerate().generate(**args)
    def test_mixed_image_order_and_reasoning(self):
        out=self.run_node(images=[torch.zeros(1,8,12,3),torch.ones(1,12,8,3)],extra_body=['{"top_p":0.9}']);self.assertEqual(out[:2],('answer','reason'));self.assertEqual(len(Handler.seen),1)
        path,headers,body=Handler.seen[0];self.assertEqual(path,'/v1/chat/completions');self.assertEqual(body['seed'],42);self.assertEqual(body['top_p'],.9);self.assertFalse(body['stream']);self.assertEqual(body['messages'][0],{'role':'system','content':'SYS'});parts=body['messages'][1]['content'];self.assertEqual(parts[0]['text'],'PROMPT')
        imgs=[Image.open(io.BytesIO(base64.b64decode(p['image_url']['url'].split(',')[1]))) for p in parts[1:]];self.assertEqual([x.size for x in imgs],[(12,8),(8,12)]);self.assertEqual([x.getpixel((0,0)) for x in imgs],[(0,0,0),(255,255,255)])
    def test_text_only(self):
        self.run_node(seed=[-1]);body=Handler.seen[0][2];self.assertEqual(body['messages'][1]['content'],'PROMPT');self.assertNotIn('seed',body)
    def test_invalid_images(self):
        for imgs in ([torch.zeros(2,8,8,3)], [None,torch.zeros(1,8,8,3)], [np.zeros((1,8,8,2))]):
            with self.assertRaises(ValueError):self.run_node(images=imgs)
        self.assertEqual(Handler.seen,[])
    def test_composite_is_single_image(self):self.run_node(images=[torch.zeros(1,16,16,3)]);self.assertEqual(len(Handler.seen[0][2]['messages'][1]['content']),2)
    def test_keys_bound_to_origin(self):
        key='OBVPM_DIRECTOR_API_KEY_TEST'
        with patch.dict(os.environ,{key:'test-secret',key+'_ORIGIN':self.origin}):
            self.run_node(api_key_env=[key]);self.assertEqual(Handler.seen[0][1]['Authorization'],'Bearer test-secret')
            with self.assertRaisesRegex(ValueError,'origin'):self.run_node(api_key_env=[key],base_url=['http://localhost:1/v1'])
        with self.assertRaises(ValueError):self.run_node(api_key_env=['HOME'])
        self.assertEqual(len(Handler.seen),1)
    def test_no_redirect_or_retry(self):
        Handler.status=302;Handler.location=self.base+'/other'
        with self.assertRaisesRegex(RuntimeError,'HTTP 302'):self.run_node()
        self.assertEqual(len(Handler.seen),1);Handler.status=503
        with self.assertRaisesRegex(RuntimeError,'HTTP 503'):self.run_node()
        self.assertEqual(len(Handler.seen),2)
    def test_extra_guard(self):
        for x in ('{"messages":[]}','{"stream":true}','{"model":"other"}','[]','{oops'):
            with self.assertRaises(ValueError):self.run_node(extra_body=[x])
        self.assertEqual(Handler.seen,[])
    def test_url_guard(self):
        for url in ('file:///tmp/x','http://name:secret@localhost/v1','http://localhost/v1?x=y'):
            with self.assertRaises(ValueError):og.chat_url(url)
        self.assertEqual(og.chat_url(self.base+'/'),self.base+'/chat/completions')
    def test_reasoning_forms(self):
        for msg in ({'content':'<think>R</think>A'},{'content':'R</think>A'},{'content':'A','reasoning':'R'},{'content':'A','reasoning_content':'R'}):self.assertEqual(og.split_thinking(msg),('A','R'))
        with self.assertRaises(RuntimeError):og.split_thinking({'content':'<think>unfinished'})
    def test_truncation(self):
        Handler.reply={'choices':[{'finish_reason':'length','message':{'content':'partial'}}]}
        with self.assertRaisesRegex(RuntimeError,'length'):self.run_node()

class Contracts(unittest.TestCase):
    def test_legacy_and_prepared_guard(self):
        batch=torch.zeros(2,4,4,3);single=torch.zeros(1,4,4,3)
        with self.assertRaisesRegex(ValueError,'Picture 7.*2 frames'):H3DirectorRequestBuilder().build('move',5.2,NEUTRAL_FLAVOUR,picture_7=batch)
        with self.assertRaisesRegex(ValueError,'picture_7.*2 frames'):build_context(pictures={7:batch},previews=False)
        c,_,_=build_context(pictures={7:single},use_refmods=False,previews=False);c['images'][1]=batch
        with self.assertRaisesRegex(ValueError,'Picture 1.*2 frames'):H3DirectorContextRequestBuilderBundle().build('move',NEUTRAL_FLAVOUR,c,{'length':124,'pin_specs':[]})
    def test_api_workspace(self):
        w=json.loads((ROOT/'examples/H3-Director-Portable-OBVPM-OpenAI.json').read_text());self.assertFalse(any(n['type']=='H3DirectorVRAMCleanup' for n in w['nodes']));self.assertFalse(any(n['type']=='H3DirectorVisionBudget' for n in w['nodes']));g=w['definitions']['subgraphs'][0];nodes={n['id']:n for n in g['nodes']};self.assertFalse(any('LlamaCpp' in n['type'] for n in nodes.values()));self.assertEqual([n['id'] for n in nodes.values() if n['type']=='H3DirectorOpenAIGenerate'],[2,6]);self.assertEqual(nodes[2]['inputs'][2]['link'],35);self.assertIsNone(nodes[6]['inputs'][2]['link']);self.assertFalse(any(n['type']=='H3DirectorVRAMHandoff' for n in nodes.values()));self.assertEqual([nodes[i]['widgets_values_named']['temperature'] for i in (2,6)],[.45,.5]);self.assertEqual([nodes[i]['widgets_values_named']['max_tokens'] for i in (2,6)],[4096,2048]);self.assertTrue(all(not nodes[i]['widgets_values_named']['model'] and not nodes[i]['widgets_values_named']['api_key_env'] for i in (2,6)))
