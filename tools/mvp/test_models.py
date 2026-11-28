import json
import os
import unittest
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
from engine import InputError, model_call
from models import ModelStore

class ModelTests(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ,{},clear=True): self.store=ModelStore()
    def profile(self,**changes):
        return {'name':'模型A','url':'https://example.com/v1/chat/completions','model':'model-a','key':'test-secret',**changes}
    def test_two_profiles_no_secret_readback(self):
        a=self.store.save(self.profile()); b=self.store.save(self.profile(name='模型B',model='model-b',key='secret-b'))
        self.assertNotIn('test-secret',json.dumps(self.store.list()))
        self.assertNotIn('secret-b',json.dumps(self.store.list()))
        self.assertEqual(self.store.get(a)['model'],'model-a')
        self.assertEqual(self.store.get(b)['model'],'model-b')
        with self.assertRaises(InputError): self.store.get(None)
    def test_edit_retains_key_delete_and_reset(self):
        a=self.store.save(self.profile())
        self.store.save(self.profile(id=a,key='',model='edited'))
        self.assertEqual(self.store.get(a)['key'],'test-secret')
        self.store.delete(a)
        with self.assertRaises(InputError): self.store.get(a)
        self.assertEqual(self.store.list(),[])
        with patch.dict(os.environ,{},clear=True): self.assertEqual(ModelStore().list(),[])
    def test_url_and_input_rejections(self):
        for url in ['http://example.com/api','https://key@example.com/api','https://example.com/api?key=x','https://example.com/api#x','file:///tmp/x']:
            with self.subTest(url=url),self.assertRaises(InputError): self.store.save(self.profile(url=url))
        for values in [dict(key=''),dict(key='test\r\ninjected'),dict(model=3),dict(id=[]),dict(extra=True)]:
            with self.subTest(values=values),self.assertRaises(InputError): self.store.save(self.profile(**values))
        self.store.save(self.profile(url='http://127.0.0.1:18767/chat/completions'))
    def test_redirect_rejected_without_forwarding_key(self):
        calls=[]
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                calls.append(self.path)
                self.send_response(307);self.send_header('Location','/another');self.end_headers()
            def log_message(self,*args): pass
        server=HTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with self.assertRaises(InputError):
                model_call({},self.profile(url=f'http://127.0.0.1:{server.server_port}/model'))
            self.assertEqual(calls,['/model'])
        finally: server.shutdown();server.server_close();thread.join()

if __name__=='__main__':
    from engine import ROOT
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ModelTests))
    (ROOT/'artifacts/item-0001/model-tests.json').write_text(json.dumps({'result':'PASS' if result.wasSuccessful() else 'FAIL',
        'test_groups':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'storage':'session memory'},indent=2),encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
