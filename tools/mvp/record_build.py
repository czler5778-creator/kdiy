"""Re-run construction/browser assertions then record graded acceptance."""
import json
import subprocess
import sys
from engine import ROOT
from test_build import run

run()
node='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
subprocess.run([node,str(ROOT/'tools/mvp/test_build_browser.cjs')],cwd=ROOT,check=True)
out=ROOT/'artifacts/item-0010'
assert json.loads((out/'browser-tests.json').read_text(encoding='utf-8'))['result']=='PASS'
sys.path.insert(0,str(ROOT/'collab-system/platform'))
import core
results={
 'ITEM-0010':[(False,'候选与相同校验已复用，网页本地从零构筑通过；从零AI受控HTTP已通过；尚缺真实AI联调与取胜路线质量证据'),(True,'自有库存/缺卡清单/分稀有度预算与来源版本经边界断言验证')],
 'ITEM-0011':[(True,'网页JSON手工拥有数输入、修改与纠错；非法值拒绝'),(True,'规则218成本来源与profile版本随输出，未知成本拒绝，缺卡逐ID列出'),(True,'不使用账号接口；页面告知收藏仅请求内存使用，不持久保存')],
}
backup=out/'register-before.json'
if not backup.exists(): backup.write_text(json.dumps([i for i in core.registry() if i['id'] in results],ensure_ascii=False,indent=2),encoding='utf-8')
evidence='docs/tasks/2026-10-02-ITEM-0010-从零构筑.md；重跑 tools/mvp/record_build.py（59构筑断言+11实际Edge断言）；artifacts/item-0010/verification.json、browser-tests.json；本地费用启发式，真实AI/取胜路线/在线官方导入未验证；bot可验证；正式门禁未配置未执行'
for ident,points in results.items():
 core.update_item({'id':ident,'owner_role':'Codex','evidence':evidence,'origin_session':'codex-item0010'})
 core.record_verdict({'id':ident,'status':'完成' if all(ok for ok,_ in points) else '待验证','origin_session':'codex-item0010',
  'results':[{'index':i+1,'result':'pass' if ok else 'fail','note':note} for i,(ok,note) in enumerate(points)],
  'note':'仅本地程序证据；未将费用排序当AI策略，前置0009/许可状态保留'})
print('Recorded ITEM-0010 1/2; ITEM-0011 3/3. ITEM-0012 uses verify_item0012.py --record.')

