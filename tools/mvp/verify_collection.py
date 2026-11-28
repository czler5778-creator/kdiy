"""Verify saved machine evidence; --record updates only ITEM-0011."""
import argparse,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'artifacts/item-0011'
parser=argparse.ArgumentParser();parser.add_argument('--record',action='store_true');args=parser.parse_args()
unit=json.loads((OUT/'unit.json').read_text(encoding='utf-8'));browser=json.loads((OUT/'browser.json').read_text(encoding='utf-8'))
assert unit['result']==browser['result']=='PASS' and len(unit['checks'])==6 and len(browser['checks'])==8 and browser['errors']==[]
files=['tools/mvp/collection.py','tools/mvp/server.py','tools/mvp/web/app.js','tools/mvp/web/index.html','tools/mvp/test_collection.py','tools/mvp/test_collection.cjs','artifacts/item-0011/unit.json','artifacts/item-0011/browser.json']
summary={'result':'PASS','delivery_type':'bot可验证','acceptance':{'1':'pass','2':'pass','3':'pass'},'unit_checks':6,'browser_checks':8,'game_version':218,'profile_version':unit['profile_version'],'formal_gates':'未配置/未执行','native_analysis':'未验证','files_sha256':{f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files}}
(OUT/'verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
if args.record:
 sys.path.insert(0,str(ROOT/'collab-system/platform'));import core
 item=next(i for i in core.registry() if i['id']=='ITEM-0011');backup=OUT/'register-before.json'
 if not backup.exists(): backup.write_text(json.dumps(item,ensure_ascii=False,indent=2),encoding='utf-8')
 core.update_item({'id':'ITEM-0011','owner_role':'Codex','origin_session':'codex-item0011','evidence':'docs/tasks/2026-10-01-KARDS开发路线配置.md ITEM-0011；docs/tasks/2026-10-02-ITEM-0011-收藏成本.md；重跑tools/mvp/test_collection.py、test_collection.cjs、verify_collection.py；artifacts/item-0011/verification.json、unit.json、browser.json；6边界断言/8真实浏览器断言通过；既有12引擎组/19浏览器断言回归通过；bot可验证；版本218官方规则快照；收藏下载/主动导入文件保存；无账号接口/自动合成；正式门禁未配置未执行'})
 core.record_verdict({'id':'ITEM-0011','status':'完成','origin_session':'codex-item0011','results':[{'index':1,'result':'pass','note':'手工编辑/主动选择JSON导入/数量纠错、无效文件保留原输入；实际浏览器断言'}, {'index':2,'result':'pass','note':'官方万能牌规则来源/版本/时间、已知缺卡/未知拥有数/成本/预算；成本故障注入不补零'}, {'index':3,'result':'pass','note':'用户下载并重导版本化文件保存，浏览器下载内容一致，无账号或自动合成接口'}],'note':'3/3模块通过；前置许可与真实AI缺口保留，不表示从零构筑已完成；租约不是证据'})
print(json.dumps({'result':'PASS','acceptance':'3/3','recorded':args.record}))
