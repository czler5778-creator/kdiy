import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'collab-system/platform'))
import core
draft={'title':'建立完整对战机制知识库','module':'mechanics','type':'feature','status':'待评估',
 'blocks_acceptance':'否','parent':'ITEM-0001','owner_role':'Codex','direction':'DIR-0001',
 'clause':'docs/tasks/2026-10-02-ITEM-0017-对战机制库.md；前置：ITEM-0003',
 'acceptance':'① 基础区域、行动、战斗关键词及扩展机制有来源、版本、边界，完整验收无未核实核心机制或时序缺口；② 官方版本218全卡池效果、属性与衍生关系完整索引，映射可重跑且不冒充完整语义理解；③ 完整性断言及查询案例可重跑，未知交互不猜测，记录文件依据、未验证项及回滚'}
if not any(x['id']=='ITEM-0017' for x in core.registry()):
 p=core.preview_items({'items':[draft]})
 (ROOT/'artifacts/mechanics/item-preview.json').write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding='utf-8')
 print(core.create_items({'items':[draft],'confirm':True,'rows_before':p['rows_before'],'origin_session':'codex-mechanics'}))
