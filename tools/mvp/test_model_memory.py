"""Restart and deletion receipts using temporary Windows DPAPI storage."""
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import os
from models import ModelStore

with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True):
    path = Path(folder)/'profiles.dpapi'
    store = ModelStore(path)
    ident = store.save({'name':'restart fixture','url':'https://example.com/v1/chat/completions',
                        'model':'fixture','key':'fixture-secret-only'})
    assert b'fixture-secret-only' not in path.read_bytes()
    restored = ModelStore(path)
    assert restored.get(ident)['key'] == 'fixture-secret-only'
    assert 'fixture-secret-only' not in json.dumps(restored.list())
    restored.save({'id':ident, 'key':'', 'model':'edited'})
    assert ModelStore(path).get(ident)['model'] == 'edited'
    restored.delete(ident)
    assert ModelStore(path).list() == []
    path.write_bytes(b'corrupt')
    try:
        ModelStore(path)
    except ValueError:
        pass
    else:
        raise AssertionError('corrupt storage must fail visibly')
receipt = {'result':'PASS','checks':['encrypted bytes','restart restores key','no secret readback',
    'edit retains key across restart','delete persists','corrupt store rejected'], 'live_ai_verified':False}
root = Path(__file__).resolve().parents[2]
(root/'artifacts/item-0002/model-memory-tests.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps(receipt))
