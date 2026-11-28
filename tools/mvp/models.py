"""Local model profiles, optionally protected with Windows user DPAPI."""
import ctypes
import json
import os
from pathlib import Path
import tempfile
import threading
import uuid
from urllib.parse import urlsplit
from engine import InputError

def protect(data, decrypt=False):
    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise InputError('无法读取或保存本机加密模型配置')
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        kernel = ctypes.WinDLL('kernel32')
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree(ctypes.cast(target.data, ctypes.c_void_p))

class ModelStore:
    def __init__(self, storage_path=None):
        self.lock=threading.RLock()
        self.profiles={}
        self.storage_path = Path(storage_path) if storage_path else None
        if self.storage_path and self.storage_path.exists():
            self.profiles = json.loads(protect(self.storage_path.read_bytes(), decrypt=True))
        if all(os.environ.get(k) for k in ['KARDS_AI_URL','KARDS_AI_MODEL','KARDS_AI_KEY']):
            self.save({'id':'environment','name':'环境变量模型','url':os.environ['KARDS_AI_URL'],
                       'model':os.environ['KARDS_AI_MODEL'],'key':os.environ['KARDS_AI_KEY']})

    def persist(self, profiles):
        if not self.storage_path:
            return
        encrypted = protect(json.dumps(profiles, ensure_ascii=False).encode('utf-8'))
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=self.storage_path.parent, suffix='.tmp')
        try:
            with os.fdopen(handle, 'wb') as stream:
                stream.write(encrypted)
            Path(temporary).replace(self.storage_path)
        finally:
            Path(temporary).unlink(missing_ok=True)

    def list(self):
        with self.lock:
            return [{'id':p['id'],'name':p['name'],'url':p['url'],'model':p['model'],
                     'key_configured':bool(p['key'])} for p in self.profiles.values()]

    def save(self,data):
        if set(data)-{'id','name','url','model','key'}: raise InputError('未知模型配置字段')
        with self.lock:
            if 'id' in data and not isinstance(data['id'],str): raise InputError('无效模型配置ID')
            ident=data.get('id') or uuid.uuid4().hex
            if not isinstance(ident,str) or len(ident)>80: raise InputError('无效模型配置ID')
            old=self.profiles.get(ident,{})
            values={k:data.get(k,old.get(k,'')) for k in ['name','url','model','key']}
            if not values['key']: values['key']=old.get('key','')
            if any(not isinstance(v,str) or not v.strip() or len(v)>4000 or '\r' in v or '\n' in v for v in values.values()):
                raise InputError('请填写名称、完整API地址、模型名和密钥（编辑时密钥留空可保留）')
            parsed=urlsplit(values['url'])
            if parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.hostname:
                raise InputError('API地址不能包含账号、密码、查询参数或片段')
            if parsed.scheme!='https' and not (parsed.scheme=='http' and parsed.hostname=='127.0.0.1'):
                raise InputError('API须使用HTTPS或本地127.0.0.1服务')
            profiles = {**self.profiles, ident: {'id':ident,**values}}
            self.persist(profiles)
            self.profiles = profiles
            return ident

    def get(self,ident):
        with self.lock:
            if ident is None and len(self.profiles)==1: ident=next(iter(self.profiles))
            if not isinstance(ident,str) or ident not in self.profiles: raise InputError('请在网页配置并选择本次使用的模型')
            return dict(self.profiles[ident])

    def delete(self,ident):
        with self.lock:
            if not isinstance(ident,str) or ident not in self.profiles: raise InputError('模型配置不存在')
            profiles = dict(self.profiles)
            del profiles[ident]
            self.persist(profiles)
            self.profiles = profiles
