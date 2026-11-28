"""Record module evidence and 3/3 acceptance through project platform API."""
import hashlib
import json
import sys
from datetime import datetime,timezone,timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'artifacts/item-0005'
sys.path.insert(0,str(ROOT/'collab-system/platform'))
import core

verification=json.loads((OUT/'verification.json').read_text(encoding='utf-8'))
profile=json.loads((OUT/'profile-verification.json').read_text(encoding='utf-8'))
assert verification['result']==profile['result']=='PASS'
assert verification['failures']==verification['errors']==0
assert verification['profile_version']==profile['profile_version']
files=['tools/deck_rules/validator.py','tools/deck_rules/validate.py','tools/deck_rules/test_validator.py',
       'tools/deck_rules/build_profile.py','data/rules/kards-v218.json',
       'artifacts/item-0005/verification.json','artifacts/item-0005/profile-verification.json']
summary={'result':'PASS','date':datetime.now(timezone(timedelta(hours=8))).isoformat(),
         'game_version':218,'tests':verification['tests'],'asserted_cases':verification['asserted_cases'],
         'cli_cases':verification['cli_cases'],'collectible':profile['collectible'],'excluded':profile['excluded'],
         'files_sha256':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files},
         'formal_project_gates':'not configured/not run',
         'client_import_and_mvp':'not verified', 'acceptance':{'1':'pass','2':'pass','3':'pass'},
         'delivery_type':'bot可验证'}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
item=next(i for i in core.registry() if i['id']=='ITEM-0005')
backup=OUT/'register-before.json'
if not backup.exists(): backup.write_text(json.dumps(item,ensure_ascii=False,indent=2),encoding='utf-8')
evidence=('docs/tasks/2026-10-02-ITEM-0005-规则校验.md；可重跑：tools/deck_rules/build_profile.py --verify、'
          'tools/deck_rules/test_validator.py（运行方式见 tools/deck_rules/README.md）；'
          'artifacts/item-0005/summary.json、profile-verification.json、verification.json；'
          f'版本218，标准/经典，1517可构筑/129衍生；{verification["asserted_cases"]}具名断言、'
          f'{verification["cli_cases"]}CLI样例，0失败；bot可验证；正式门禁未配置未执行；不包含代码或客户端导入')
core.update_item({'id':'ITEM-0005','owner_role':'Codex','evidence':evidence,'origin_session':'codex-item0005'})
core.record_verdict({'id':'ITEM-0005','status':'完成','origin_session':'codex-item0005',
    'results':[{'index':1,'result':'pass','note':'官方规则及1517可构筑集合核实；标准/经典、主盟国/流亡/精英/副本/总部样例'},
               {'index':2,'result':'pass','note':'库存、锁定副本、换卡上限、分稀有度万能牌及缺失成本拒绝确认'},
               {'index':3,'result':'pass','note':'57具名断言与5CLI输入，合法通过、违规拒绝、错误可定位'}],
    'note':'本地结构化规则模块完成；前置状态保留，代码/客户端导入、许可和MVP闭环未验收'})
print('ITEM-0005 recorded: 完成; acceptance 3/3')
