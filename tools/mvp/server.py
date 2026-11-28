"""Serve the local-only MVP; no dependencies, accounts or automatic crafting."""
import argparse
import json
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from engine import Catalog, InputError, ModelResponseError, ProviderError, model_call, recommend, validate
import layout
from models import ModelStore
from analysis import advice
from collection import normalize, report, costs
from build import construct, construct_ai
from understanding import analyze as understand, enrich, refine, route_uncertainties, pad_assessment
from corrections import default_store as correction_store, register_on_platform, chain as correction_chain, ai_knowledge
from corrections import CARD_ROLES, DESTINATIONS, FINDINGS, KINDS as CORRECTION_KINDS
from diy import DesignReviewer
from deck_methods import review as review_methods, compare as compare_methods
from learning import default_store,MAX_BYTES
from feedback import FeedbackStore
from friendly_ui import metadata as ui_metadata,parse as ui_parse
from value_system import report as value_report,context as value_context

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'card_data'))
from version_bundle import verify as verify_version_bundle  # noqa: E402

_deck_notes_cache = None


def deck_note(code):
    """所有者卡组说明（A-a）：按卡组代码取 name/description，用于理解页展示。"""
    global _deck_notes_cache
    if _deck_notes_cache is None:
        _deck_notes_cache = {}
        audit = Path(__file__).resolve().parents[2] / 'artifacts' / 'item-0015' / 'owner-deck-audit.json'
        try:
            for row in json.loads(audit.read_text(encoding='utf-8')).get('decks') or []:
                _deck_notes_cache[row.get('code')] = {'id': row.get('id'), 'name': row.get('name'),
                                                     'description': row.get('description')}
        except (OSError, ValueError):
            _deck_notes_cache = {}
    return _deck_notes_cache.get(code or '')


verify_version_bundle()  # fail closed if card/rules/mechanics/CKB bundle changed
CATALOG=Catalog()
DIY=DesignReviewer(CATALOG)
LEARNING=default_store()
FEEDBACK=FeedbackStore()
CORRECTIONS=correction_store()
MODELS=ModelStore(None if os.environ.get('KARDS_MODEL_STORAGE') == 'memory' else
    Path(__file__).resolve().parents[2]/'platform/local/model-profiles.dpapi')
WEB=Path(__file__).resolve().parent/'web'

class LocalServer(ThreadingHTTPServer):
    allow_reuse_address=False
    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()


def watch_active_pointer(server, baseline, stop, restart):
    """Drain old-version requests and restart if the active release changes."""
    while not stop.wait(0.2):
        try:
            current = layout.live_pointer()
            unchanged = current == baseline
        except (OSError, ValueError):
            unchanged = False  # an unreadable new pointer must not leave stale data serving
        if not unchanged:
            restart.set()
            server.shutdown()
            return

class Handler(BaseHTTPRequestHandler):
    def reply(self,status,value,kind='application/json; charset=utf-8'):
        data=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'")
        self.end_headers(); self.wfile.write(data)

    def local(self):
        expected='127.0.0.1:'+str(self.server.server_port)
        return self.headers.get('Host')==expected and self.headers.get('Origin', 'http://'+expected)=='http://'+expected

    def do_GET(self):
        if not self.local(): return self.reply(403,{'error':'仅允许本地来源'})
        if self.path=='/api/config': return self.reply(200,{'game_version':CATALOG.profile['game_version'],'modes':['standard','classic'],
            'scope':'本地研究原型；数据许可、真实AI与官方导入兼容性须独立验收',
            'model_configured':bool(MODELS.list()),'models':MODELS.list(),
            'model_storage':'windows_user_encrypted' if MODELS.storage_path else 'session_memory'})
        if self.path=='/api/ui/catalog':return self.reply(200,ui_metadata(CATALOG))
        if self.path=='/api/models': return self.reply(200,{'models':MODELS.list()})
        if self.path=='/api/learning/cases':return self.reply(200,LEARNING.list())
        if self.path=='/api/feedback/list':return self.reply(200,FEEDBACK.list())
        if self.path=='/api/learning/export':return self.reply(200,{'package':LEARNING.export()})
        if self.path=='/api/corrections':return self.reply(200,{'corrections':CORRECTIONS.list(),
            'vocabulary':{'kinds':CORRECTION_KINDS,'roles':CARD_ROLES,'destinations':DESTINATIONS,'findings':FINDINGS},
            'chain':correction_chain(),
            'scope':'所有者纠错是程序内数据：命中即在分析结果里生效，可停用、可改修订；只改程序的标签，不改官方牌文'})
        if self.path=='/api/diy/meta': return self.reply(200,DIY.metadata())
        if self.path=='/api/collection/costs': return self.reply(200,costs(CATALOG.profile))
        if self.path=='/api/understanding/examples':
            examples=[]
            for name in ('owner-reference-decks-2026-10-02.json','owner-reference-deck-11-2026-10-02.json'):
                source=json.loads((Path(__file__).resolve().parents[2]/'data/quality'/name).read_text(encoding='utf-8'))
                examples.extend({'id':x['id'],'name':x['name'],'code':x['code']} for x in source['decks'])
            return self.reply(200,{'examples':examples,'scope':'所有者校准样例；原始版本/模式/实战强度未确认'})
        files={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/understanding.js':('understanding.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
        files.update({route:('index.html','text/html; charset=utf-8') for route in ['/import','/build','/understanding','/learning','/methods','/settings']})
        files.update({'/value.js':('value.js','text/javascript; charset=utf-8'),'/tabs.js':('tabs.js','text/javascript; charset=utf-8'),'/friendly.js':('friendly.js','text/javascript; charset=utf-8'),'/diy':('diy.html','text/html; charset=utf-8'),
                      '/corrections.js':('corrections.js','text/javascript; charset=utf-8'),
                      '/radar.js':('radar.js','text/javascript; charset=utf-8'),
                      '/methods.js':('methods.js','text/javascript; charset=utf-8'),
                      '/learning.js':('learning.js','text/javascript; charset=utf-8'),
                      '/feedback.js':('feedback.js','text/javascript; charset=utf-8'),
                      '/diy.js':('diy.js','text/javascript; charset=utf-8'),
                      '/diy.css':('diy.css','text/css; charset=utf-8')})
        if self.path not in files: return self.reply(404,{'error':'不存在'})
        name,kind=files[self.path]; self.reply(200,(WEB/name).read_bytes(),kind)

    def do_POST(self):
        if not self.local(): return self.reply(403,{'error':'仅允许本地来源'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            maximum=MAX_BYTES+1000 if self.path=='/api/learning/import' else 200000
            if not 0<length<=maximum: raise InputError('请求大小超出允许范围')
            payload=json.loads(self.rfile.read(length))
            if not isinstance(payload,dict): raise InputError('请求必须为JSON对象')
            if self.path=='/api/ui/parse':return self.reply(200,{'value':ui_parse(CATALOG,payload)})
            if self.path=='/api/learning/save':return self.reply(200,{'case':LEARNING.save(CATALOG,payload)})
            if self.path=='/api/learning/get':return self.reply(200,{'case':LEARNING.get(payload.get('id'))})
            if self.path=='/api/learning/import':return self.reply(200,LEARNING.import_package(CATALOG,payload.get('package')))
            if self.path=='/api/feedback/record':return self.reply(200,{'report':FEEDBACK.record(CATALOG,LEARNING,payload)})
            if self.path=='/api/corrections/save':return self.reply(200,{'saved':CORRECTIONS.save(payload),
                'corrections':CORRECTIONS.list()})
            if self.path=='/api/corrections/disable':
                return self.reply(200,{'saved':CORRECTIONS.disable(payload.get('id'),payload.get('expected_revision')),
                    'corrections':CORRECTIONS.list()})
            if self.path=='/api/corrections/register':
                return self.reply(200,register_on_platform(CORRECTIONS))
            if self.path=='/api/diy/review':
                return self.reply(200,DIY.review(payload.get('draft')))
            if self.path=='/api/collection/validate':
                return self.reply(200,{'collection':normalize(payload.get('collection'),CATALOG.profile)})
            if self.path=='/api/collection/report':
                return self.reply(200,report(payload.get('collection'),payload.get('deck'),CATALOG.profile))
            if self.path=='/api/models/save':
                ident=MODELS.save(payload)
                return self.reply(200,{'id':ident,'models':MODELS.list()})
            if self.path=='/api/models/delete':
                MODELS.delete(payload.get('id'))
                return self.reply(200,{'models':MODELS.list()})
            if self.path=='/api/import':
                deck=CATALOG.parse(payload.get('code'))
                goal=payload.get('goal','')
                local=understand(CATALOG,deck,payload.get('mode'),goal)
                local['learning_memory']=LEARNING.retrieve(CATALOG,deck,payload.get('mode'),goal)
                local['value_report']=value_report(CATALOG,deck,payload.get('mode'),goal,memory=local['learning_memory'])
                local['value_report']['radar']['label']='导入卡组'
                check=validate({'game_version':CATALOG.profile['game_version'],'mode':payload.get('mode'),'deck':deck,'original_deck':deck,'constraints':payload.get('constraints',{})},CATALOG.profile)
                return self.reply(200,{'deck':deck,'cards':[{'count':e['count'],**CATALOG.cards[e['card_id']]} for e in deck['cards']],
                    'code':CATALOG.export(deck),'validation':check,'diagnosis':CATALOG.diagnose(deck),
                    'advice':advice(CATALOG,deck,payload.get('goal','')),
                    'understanding':local,'construction_review':review_methods(CATALOG,deck,goal,local=local)})
            if self.path=='/api/deck-review':
                deck=CATALOG.parse(payload.get('code'))
                check=validate({'game_version':CATALOG.profile['game_version'],'mode':payload.get('mode'),'deck':deck,
                                'constraints':payload.get('constraints',{})},CATALOG.profile)
                if not check['valid']:return self.reply(422,{'error':'卡组未通过当前模式与资源校验','validation':check})
                result=review_methods(CATALOG,deck,payload.get('goal',''),payload.get('style'))
                if 'resource_state' in payload:
                    from deck_resources import inspect
                    result['resource_check']=inspect(CATALOG,deck,payload['resource_state'])
                if payload.get('before_code'):
                    before=CATALOG.parse(payload['before_code'])
                    before_check=validate({'game_version':CATALOG.profile['game_version'],'mode':payload.get('mode'),'deck':before,'constraints':{}},CATALOG.profile)
                    if not before_check['valid']:raise InputError('调整前卡组未通过模式校验')
                    result['iteration']=compare_methods(review_methods(CATALOG,before,payload.get('goal',''),payload.get('style')),result)
                memory=LEARNING.retrieve(CATALOG,deck,payload.get('mode'),payload.get('goal',''))
                result['value_report']=value_report(CATALOG,deck,payload.get('mode'),payload.get('goal',''),before=before if payload.get('before_code') else None,method=result,memory=memory)
                # 换卡前/后：report() 已按 before 挂好 radar / radar_before / radar_comparison。
                return self.reply(200,result)
            if self.path in ('/api/understand','/api/understand-ai'):
                deck=CATALOG.parse(payload.get('code'))
                goal=payload.get('goal','')
                if not isinstance(goal,str) or len(goal)>4000: raise InputError('理解目标须为最多4000字符的文本')
                check=validate({'game_version':CATALOG.profile['game_version'],'mode':payload.get('mode'),'deck':deck,'constraints':{}},CATALOG.profile)
                if not check['valid']: return self.reply(422,{'error':'卡组未通过当前模式校验','validation':check})
                rules=CORRECTIONS.list(active_only=True)
                local=understand(CATALOG,deck,payload.get('mode'),goal,corrections=rules)
                if self.path=='/api/understand-ai':
                    profile=MODELS.get(payload.get('model_id'))
                    context={'task':'understand','goal':goal,'mode':payload.get('mode'),'game_version':CATALOG.profile['game_version'],
                             'cards':[{'count':e['count'],**CATALOG.cards[e['card_id']]} for e in deck['cards']],
                             'local':local,'learning_memory':LEARNING.retrieve(CATALOG,deck,payload.get('mode'),goal)}
                    local['learning_memory']=context['learning_memory']
                    context['value_framework']=value_context(CATALOG,deck,payload.get('mode'),goal,memory=context['learning_memory'])
                    context['deck_plan']=local['strategy']
                    context['owner_corrections']=ai_knowledge(rules,local['strategy'].get('corrections_applied'))
                    for card in context['cards']:
                        facts=CATALOG.official_details(card['card_id'])
                        card.update({key:facts[key] for key in ('attack','defense','operation_cost')})
                    try:
                        local=refine(CATALOG,local,context,profile,model_call,deck)
                    except InputError as error:
                        # The local analysis already succeeded; only the AI layer failed.
                        return self.reply(422,{'error':'AI返回的内容不完整：'+str(error)+'（程序分析已完成，可先看「程序合成」部分）',
                                               'stage':'ai','model':profile['model']})
                    # AI 漏答的维度用程序读数占位并标注来源，避免"少一维就整轮失败"。
                    local['ai']=pad_assessment(local,local.get('ai') or {})
                    local['model']={k:profile[k] for k in ('id','name','model')}
                else:local['learning_memory']=LEARNING.retrieve(CATALOG,deck,payload.get('mode'),goal)
                local['uncertainty_routes']=route_uncertainties((local.get('ai') or {}).get('uncertainties') or
                                                                local['strategy'].get('unknowns') or [],
                                                                'AI' if local.get('ai') else '程序',corrections=rules)
                local['value_report']=value_report(CATALOG,deck,payload.get('mode'),goal,memory=local['learning_memory'])
                # 雷达图由 value_system.report() 统一挂载，这里只改标签，避免两套算法。
                local['value_report']['radar']['label']='本页卡组'
                local['learning_seed']=LEARNING.capture(CATALOG,CATALOG.export(deck),payload.get('mode'),goal,local)
                note=deck_note(payload.get('code'))
                if note: local['deck_note']=note
                return self.reply(200,local)
            if self.path=='/api/build':
                return self.reply(200,construct(CATALOG,payload))
            if self.path=='/api/build-ai':
                profile=MODELS.get(payload.pop('model_id',None))
                result=construct_ai(CATALOG,payload,lambda context:model_call(context,profile))
                result['model']={k:profile[k] for k in ('id','name','model')}
                return self.reply(200,result)
            if self.path=='/api/recommend':
                profile=MODELS.get(payload.get('model_id'))
                result=recommend(CATALOG,payload,lambda context:model_call(context,profile))
                result['model']={k:profile[k] for k in ['id','name','model']}
                return self.reply(200,result)
            if self.path=='/api/deck-sim':
                import sys as _sys
                _root = Path(__file__).resolve().parents[2]
                for _p in (_root/'tools'/'sim', _root/'tools'/'kb'):
                    if str(_p) not in _sys.path:
                        _sys.path.insert(0, str(_p))
                import deck_sim as _deck_sim
                code = payload.get('code')
                if not isinstance(code, str) or not code.strip():
                    raise InputError('缺少卡组代码')
                mode = payload.get('mode') or 'standard'
                seeds = payload.get('seeds') or [1]
                if not isinstance(seeds, list) or not seeds or len(seeds) > 3:
                    seeds = [1]
                result = _deck_sim.simulate_deck(code, mode=mode,
                                                 seeds=[int(s) for s in seeds],
                                                 max_steps=60)
                return self.reply(200, result)
            if self.path=='/api/deck-context':
                import sys as _sys
                _root = Path(__file__).resolve().parents[2]
                for _p in (_root/'tools'/'sim', _root/'tools'/'kb'):
                    if str(_p) not in _sys.path:
                        _sys.path.insert(0, str(_p))
                import ai_deck_integration as _ai_deck
                code = payload.get('code')
                if not isinstance(code, str) or not code.strip():
                    raise InputError('缺少卡组代码')
                mode = payload.get('mode') or 'standard'
                question = payload.get('question')
                result = (_ai_deck.answer_deck_question(code, question, mode)
                          if isinstance(question, str) and question.strip()
                          else _ai_deck.deck_context(code, mode))
                return self.reply(200, result)
            if self.path=='/api/export':
                check=validate(payload,CATALOG.profile)
                if not check['valid']: return self.reply(422,check)
                return self.reply(200,{'code':CATALOG.export(payload['deck']),'validation':check})
            return self.reply(404,{'error':'不存在'})
        except ProviderError as error: self.reply(503,{'error':str(error),'stage':'model_service'})
        except ModelResponseError as error: self.reply(422,{'error':str(error),'stage':'model_response'})
        except (ValueError,KeyError,TypeError) as error: self.reply(400,{'error':str(error)})
        except Exception: self.reply(500,{'error':'内部错误；未修改原卡组'})

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8767)
    parser.add_argument('--verify-startup',action='store_true',
                        help='只跑启动校验（版本包+目录+规则档）并打印 JSON，然后退出；不绑定端口')
    args=parser.parse_args()
    if args.verify_startup:
        # 模块导入已经执行了与真正启动相同的两步：verify_version_bundle() 与 Catalog()。
        # 这里只把结果说清楚并退出，供发布演练/巡检当"玩家服务启动"入口使用。
        print(json.dumps({'ok': True, 'service': 'kdiy-mvp',
                          'game_version': CATALOG.profile['game_version'],
                          'release': CATALOG.release_id,
                          'catalog_version': CATALOG.profile['catalog_version'],
                          'profile_version': CATALOG.profile['profile_version'],
                          'cards': len(CATALOG.cards)}, ensure_ascii=False))
        raise SystemExit(0)
    baseline = layout.pointer()  # the same process-bound snapshot used by CATALOG
    server=LocalServer(('127.0.0.1',args.port),Handler)
    stop, restart = threading.Event(), threading.Event()
    watcher = threading.Thread(target=watch_active_pointer,
                               args=(server, baseline, stop, restart), daemon=True)
    watcher.start()
    print(f'KARDS MVP http://127.0.0.1:{args.port}',flush=True)
    try:
        server.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()  # waits for in-flight request threads before starting the new process
        watcher.join(timeout=1)
    if restart.is_set():
        child = subprocess.Popen([sys.executable, '-X', 'utf8', str(Path(__file__).resolve()),
                                  '--port', str(args.port)], cwd=str(ROOT), close_fds=True)
        print(f'KARDS MVP active release changed; restarted pid={child.pid}', flush=True)
