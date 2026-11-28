"""Write ITEM-0003 evidence via the project's existing collaboration API."""
import json
import sys
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'collab-system/platform'))
import core

item=next(i for i in core.registry() if i['id']=='ITEM-0003')
backup=ROOT/'artifacts/item-0003/register-before-close.json'
if not backup.exists():
    backup.write_text(json.dumps(item,ensure_ascii=False,indent=2),encoding='utf-8')
for name in ['official-verification.json','version-audit.json','mode-verification.json']:
    assert json.loads((ROOT/'artifacts/item-0003'/name).read_text(encoding='utf-8'))['result']=='PASS'
contract=json.loads((ROOT/'data/cards/item0003-acceptance.json').read_text(encoding='utf-8'))
subprocess.run([sys.executable,str(ROOT/'tools/card_data/verify_item0003.py'),'--before-record'],cwd=ROOT,check=True)
evidence=('docs/tasks/2026-10-02-ITEM-0003-卡牌数据核实.md；'
          '可重跑：tools/card_data/official_database.py verify、version_audit.py verify（参数见 data/cards/README.md）；'
          'artifacts/item-0003/official-verification.json、version-audit.json、source-comparison.json、mode-verification.json；'
          '重跑tools/card_data/mode_database.py verify、verify_item0003.py；汇总artifacts/item-0003/recheck-verification.json；官方版本218/v53，1646唯一ID，字段/哈希/SQLite/版本全量复核通过；'
          '新版数据库保存标准954/经典1517/衍生排除129；ITEM-0002已完成；'
          '2026-10-02所有者确认调整①，口径data/cards/item0003-acceptance.json；'
          '许可/固定更新周期/长期ID合约仍未证实；官方不可用时优先考虑KARDS Decker；bot可验证；正式门禁未配置未执行')
core.update_item({'id':'ITEM-0003','owner_role':'Codex','evidence':evidence,
                  'acceptance':contract['acceptance'],'origin_session':'codex-item0003-close'})
core.record_verdict({'id':'ITEM-0003','status':'完成','origin_session':'codex-item0003-close',
    'results':[{'index':1,'result':'pass','note':'按所有者确认的新口径：来源/使用条件快照、版本与全量ID对照可重跑；明确未证实项及社区备用来源，不声称取得目标应用许可'},
               {'index':2,'result':'pass','note':'全部要求字段保存；新版本数据库全1646条模式映射重算通过，标准954/经典1517/两模式排除129；原始未知值保留NULL'},
               {'index':3,'result':'pass','note':'官方来源及版本全量核对，未知字段显式NULL，无DIY资料输入或改动'}],
    'note':'所有者确认调整①后3/3完成；原口径2/3结论保留为历史；许可/固定更新周期/长期ID合约仍未证实；不解除许可限制'})
print('ITEM-0003 recorded: 完成; 3/3 acceptance points pass under owner-approved criteria')
