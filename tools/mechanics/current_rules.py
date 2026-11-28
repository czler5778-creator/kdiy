"""ITEM-0017 current knowledge view; historical snapshots remain provenance only."""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULINGS = 'artifacts/sim/owner-rulings-20261008/rulings.json'
POLICY = 'platform/verification-scope.json'
# Explicit relevance, not keyword inference. R4 defaults do not override R19 object slots.
TOPICS = {
 'R1': ['evidence'], 'R2': ['random', 'develop', 'forecast'],
 'R3': ['target', 'damage'], 'R4': ['scope', 'add', 'hand', 'deck'],
 'R5': ['remove', 'condition'], 'R6': ['choice'], 'R7': ['grant'],
 'R8': ['add', 'draw', 'hand', 'deck'], 'R9': ['condition'],
 'R10': ['repair', 'defense'], 'R11': ['adjacent'], 'R12': ['trigger'],
 'R13': ['draw'], 'R14': ['draw', 'deck', 'random'],
 'R15': ['veteran'], 'R16': ['fatigue', 'bond', 'morale_damage'],
 'R17': ['random', 'damage'], 'R18': ['heavyArmor', 'damage'],
 'R19': ['target', 'scope'], 'R20': ['choice', 'defense'],
 'R21': ['elite'], 'R22': ['navy'], 'R23': ['exile'],
 'R24': ['main_country'], 'R25': ['special'], 'R26': ['special'],
 'R27': ['remove', 'return'], 'R28': ['return', 'blitz_deploy_mode'],
 'R29': ['special'], 'R30': ['remove', 'return'],
 # 所有者 2026-10-17（goal 收尾轮）：①「友方」没写「其他」⇒ 含来源自身（scope/target）；
 # ②牌文引号名与卡池名按**家族**对齐（具名作用域/加入）。
 'R39': ['target', 'add'],
 # 所有者 2026-10-18：「德国轻型坦克是花费1-3k的坦克，中或重型是4k及以上」⇒ 重量按费用判定
 'R40': ['develop', 'random', 'target'],
 # 所有者 2026-10-18（本轮）：①被动触发不选靶（选靶只在指令使用/单位部署时）；②天气与明牌按状态建模、
 # 「奋战」＝fury；③`ki61ii_tony` 复用 `a_bridge_too_far` 的加入机制。
 'R41': ['target', 'trigger'],
 'R42': ['fury', 'grant'],
 'R43': ['trigger', 'add'],
 # 所有者 2026-10-18（轮 168）：情报相加⇒随机看未看见的手牌并标记明牌；带明牌标记的牌使用即使用明牌
 'R44': ['intel', 'target'],
}
# A disposition applies only to the named historical sub-item. Partial coverage stays open.
DISPOSITIONS = {
 ('U001', 0): ('answered', ['PLAYER-033'], '反制导致亡计及后续触发依反制→亡计→其他结算（PLAYER-033）；引擎执行仍需专项验证'),
 ('U011', 0): ('answered', ['PLAYER-033'], '同U001，反制→亡计→其他的具名链已由PLAYER-033回答；执行仍需接线'),
 ('U002', 0): ('answered', ['PLAYER-040', 'PLAYER-044', 'PLAYER-073'], '整条嵌套触发链后统一判定终局；冲击重授与终局恢复均有具名执行回执'),
 ('U002', 1): ('answered', ['PLAYER-046'], '伏击只影响对战伤害，非对战伤害不使用伏击先发/取消伤害；对战伏击依据所有者词条，代码仍需专项验证'),
 ('U004', 0): ('answered', ['PLAYER-037'], '老兵仅重置攻击、防御、行动花费，其余状态继承（PLAYER-037）；与旧“花费”措辞差异须核对代码字段'),
 ('U004', 1): ('answered', ['PLAYER-037'], '老兵其它状态继承（PLAYER-037），光环重算和行动计数执行仍须专项核验'),
 ('U005', 0): ('answered', ['PLAYER-038'], '转换为新单位，每回合一次计数重新开始（PLAYER-038）；转换执行仍未接线'),
 ('U005', 1): ('answered', ['PLAYER-045'], '转换为新单位后先重新计算光环，再判断后续触发；转换执行仍未接线'),
 ('U012', 0): ('answered', ['PLAYER-040', 'PLAYER-073'], '单个多步效果及其整条嵌套触发链结算后统一检查终局'),
 ('U012', 1): ('answered', ['PLAYER-040', 'PLAYER-073'], '单个多步效果及其整条嵌套触发链结算后统一检查终局（历史索引）'),
 ('U013', 0): ('cancelled', [], '客户端对照专项ITEM-0042已按范围关闭'),
 ('U003', 0): ('answered', ['R16', 'PLAYER-035'], '递增且协力共用计数，一整局内不重置（R16/PLAYER-035）；协力执行入口仍待接线'),
 ('U004', 2): ('cancelled', [], '客户端轨迹方向已按2026-10-07范围决定取消'),
 ('U006', 0): ('answered', ['PLAYER-039'], '开发三选一候选不重复且等权（PLAYER-039）；采样执行仍需验证'),
 ('U006', 1): ('answered', ['R27', 'R30', 'PLAYER-043'], '普通效果加入已满支援阵线不加入（PLAYER-043）；延迟返回见 R27/R30'),
 ('U007', 0): ('answered', ['PLAYER-030', 'PLAYER-040', 'PLAYER-073'], '非同时归零谁输及整条嵌套触发链后检查终局已答；具名执行回执见 ITEM-0020 任务记录'),
 ('U008', 0): ('partial', [], '全卡可执行语义覆盖仍有缺口，由ITEM-0022/ITEM-0091逐卡报告核算当前实现；本知识索引不判断每张卡已完成执行'),
 ('U008', 1): ('superseded', [], '零卡可执行是历史索引口径；当前模拟覆盖独立归属ITEM-0091，不能据索引给出当前执行卡数'),
 ('U008', 2): ('answered', [], '从句索引未匹配为零是已重跑的索引事实；后续新增未匹配仍须拒绝静默留白'),
 ('U009', 0): ('adopted_nonblocking', [], '已采用攻击两次口径；旧网页冲突保留，不将未采用的第二次移动列为阻塞'),
 ('U010', 0): ('answered', ['R28', 'PLAYER-036'], '非闪击单位等下回合、重授闪击不增加普通行动额度已答；PLAYER-036兵种行动额度须逐项验证'),
}


EXPECTED_OPEN_ITEMS = {'U001': ['反制与摧毁/亡计触发之间的排序（官方无条文、所有者未覆盖）'], 'U002': ['连锁终局与再授予/失去冲击的细节', '非冲击来源下伏击与反击的交互'], 'U003': ['与协力共用计数按同一机制处理；“一局内是否重置”未获单独条文'], 'U004': ['晋升前临时/永久增益与行动状态的继承', '光环与行动计数的继承', '客户端轨迹对照'], 'U005': ['转换后“对象身份”是否重置（首次类能力）', '光环与触发先后'], 'U006': ['候选池重复与随机权重'], 'U007': ['非同时归零的分步结算'], 'U008': ['1553张卡的可执行语义（条件/目标/量词/效果/持续/事件/随机/选择）仍需按ITEM-0022的DSL落地', '0张卡具备可执行语义；本项只交付索引层，不宣称语义理解完成', '未匹配从句为0（当前0）：任何新增未匹配都必须补模式而不是留白'], 'U009': ['“第二次操作改为移动”仍无依据（按采用口径处理，不列为阻塞缺口）'], 'U010': ['非闪击单位的等待回合与重复授予闪击的表现'], 'U011': ['反制与摧毁/亡计触发之间的排序'], 'U012': ['终局检查时点（实测不可区分）'], 'U013': []}

def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def _library_relpath():
    """当前机制库的相对路径：按 tools/provenance/layout.py 的 library_path() 派生，杜绝写死版本号。"""
    try:
        import sys as _sys
        _sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
        import layout as _layout
        path = Path(_layout.library_path())
        return path.relative_to(ROOT).as_posix() if path.is_absolute() else path.as_posix()
    except Exception:
        # 兜底：按 data/mechanics/library-v<N>.json 的最大版本号派生（不写死 N）
        found = sorted((ROOT / 'data' / 'mechanics').glob('library-v*.json'),
                       key=lambda p: int(''.join(c for c in p.stem if c.isdigit()) or 0))
        if not found:
            raise
        return found[-1].relative_to(ROOT).as_posix()


LIBRARY = _library_relpath()


# 轮 423：U010 的重复授予条已由 PLAYER-083 并入部署表现，故当前库少了该子项；
# 历史 v218 快照仍保留原文，两代口径都接受（其它缺口仍严格比对）。
ALLOWED_OPEN_ITEMS = {
    'U006': (['候选池重复与随机权重', '满支援线时“加入支援线”的失败/改投行为'],
             ['候选池重复与随机权重']),
    'U007': (['非同时归零的分步结算', '完整兵种移动/反击矩阵的剩余例外'],
             ['非同时归零的分步结算']),
    'U010': (['非闪击单位的等待回合与重复授予闪击的表现'],
             ['非闪击单位的等待回合']),
    'U012': (['可重跑对局轨迹', '终局检查时点（实测不可区分）'],
             ['终局检查时点（实测不可区分）']),
    'U013': (['该版本下的实际对局轨迹（本机无客户端；所有者未提供录像）'],
             []),
}


def _open_items_match(actual):
    for gap_id, expected in EXPECTED_OPEN_ITEMS.items():
        allowed = ALLOWED_OPEN_ITEMS.get(gap_id, (expected,))
        if actual.get(gap_id) not in allowed:
            return False
    return set(actual) == set(EXPECTED_OPEN_ITEMS)


def _current_library():
    """当前机制库：走 LIBRARY（由 tools/provenance/layout.py 的 library_path() 派生）。"""
    return read(LIBRARY)


def build(library=None):
    library = library or _current_library()
    if not _open_items_match({g['id']:g['open_items'] for g in library['unresolved']}):
        raise ValueError('Historical gap text drift: review dispositions before using the current view')
    source = read(RULINGS)
    policy = read(POLICY)
    reports = {r['id']: r for r in library['player_reports']}
    entries = []
    for row in source['rulings']:
        prefix = row['id'].split('-')[0]
        if prefix not in TOPICS:
            raise ValueError('Unmapped owner ruling: ' + row['id'])
        if row.get('basis_kind') != 'owner_ruling_official' or row.get('treated_as_official') is not True:
            raise ValueError('Ruling lacks owner official authority: '+row['id'])
        entries.append(dict(row, topics=TOPICS[prefix], source_file=RULINGS,
                            source_pointer='/rulings/' + str(len(entries)),
                            source_sha256=sha(RULINGS),
                            provenance='所有者裁定（视为官方）',
                            card_pool_sync_verified=False,
                            superseded_by='R26-special-unit-list' if prefix == 'R25' else None,
                            amended_by=['R29-special-last-item'] if prefix=='R26' else ['R30-support-full-means-never'] if prefix=='R27' else []))
    ids = {r['id'].split('-')[0] for r in entries} | set(reports)
    source_hashes = {RULINGS: sha(RULINGS), POLICY: sha(POLICY),
                     'data/mechanics/player-reports.json': sha('data/mechanics/player-reports.json'),
                     LIBRARY: sha(LIBRARY)}
    for row in library['unresolved']:
        for ref in row.get('evidence', []):
            if ref in library['sources']:
                path=library['sources'][ref]['source_file']
                if (ROOT/path).exists():
                    source_hashes[path]=sha(path)
    scenarios=read('artifacts/mechanics/trace-scenarios.json')['scenarios']
    source_hashes['artifacts/mechanics/trace-scenarios.json']=sha('artifacts/mechanics/trace-scenarios.json')
    gaps, dispositions = [], []
    seen = set()
    closed = {'cancelled', 'answered', 'superseded', 'adopted_nonblocking'}
    for old in library['unresolved']:
        remaining = []
        for index, item in enumerate(old['open_items']):
            key = (old['id'], index)
            seen.add(key)
            status, refs, note = DISPOSITIONS.get(key, ('source_missing', [], item))
            assert set(refs) <= ids, refs
            row = dict(gap=old['id'], historical_index=index, historical_text=item,
                       status=status, refs=refs, current_question=note)
            dispositions.append(row)
            if status not in closed:
                remaining.append(note)
        if remaining:
            gaps.append(dict(id=old['id'], topic=old['topic'], open_items=remaining,
                             owner='Codex', target_item='ITEM-0022' if old['id']=='U008' else 'ITEM-0020',
                             kind='implementation' if old['id']=='U008' else 'rule_basis',
                             local_scenarios=[{k:scenario[k] for k in ('id','initial','actions','observe')} for scenario in scenarios if old['id'] in scenario['gap'].split('/')],
                             scenario_status='prepared_not_executed_without_rule_basis',
                             next_action='对该具名问题查归档及一手条文；仅请求来源未覆盖的最小规则事实；取得依据后由Codex落地正反场景并重跑',
                             verification='保存原话/适用范围/源哈希；输入初态与动作，按独立规则断言状态与逐事件结果；未知保持拒绝'))
    extra = set(DISPOSITIONS) - seen
    # 缺口子项被移入 answered 后，历史 disposition 键不再出现在当前快照里；只允许这类残留键
    assert all(gap_id in {g['id'] for g in library['unresolved']} for gap_id, _ in extra), \
        'Historical gap structure changed: review dispositions'
    return dict(schema='current-mechanics/1', game_version=library['game_version'],
                library_version=library['library_version'], verification_policy=policy,
                source_hashes=source_hashes,
                rules=entries, current_unresolved=gaps, dispositions=dispositions,
                current_open_subitems=sum(len(g['open_items']) for g in gaps),
                complete_core_mechanics=False,
                scope='当前知识视图覆盖已归档裁定；历史索引不等于全卡可执行语义；无客户端验收要求')


def query(key=None, library=None):
    data = build(library)
    if key is None:
        return data
    rules = [r for r in data['rules'] if not r['superseded_by'] and (key in r['topics'] or key == r['id'])]
    return dict(status='official_report' if rules else 'unknown', key=key,
                rules=rules, source_hashes=data['source_hashes'],
                scope=data['scope'], complete_core_mechanics=False)


def write_bundle(contents):
    """Stage before replacement; restore this bundle if any replace fails."""
    before={p:p.read_bytes() if p.exists() else None for p in contents}
    staged={}
    try:
        for path, text in contents.items():
            fd,temp=tempfile.mkstemp(dir=path.parent,suffix='.tmp')
            staged[path]=Path(temp)
            with os.fdopen(fd,'w',encoding='utf-8',newline='') as stream:
                stream.write(text)
        for path,temp in staged.items():
            temp.replace(path)
    except BaseException:
        for path,raw in before.items():
            if raw is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(raw)
        raise
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)


def verify():
    data = build()
    source = read(RULINGS)['rulings']
    assert len(data['rules']) == len(source)
    for got, original in zip(data['rules'], source):
        for key, value in original.items():
            assert got[key] == value, (original['id'], key)
        assert got['source_sha256'] == sha(RULINGS)
    assert query('no-such-mechanism')['status'] == 'unknown'
    assert query('fatigue')['rules'][0]['id'].startswith('R16-')
    assert query('scope')['rules'][-1]['id'].startswith('R19-')
    assert all(g['id'] not in ('U009','U013') for g in data['current_unresolved'])
    for row in data['dispositions']:
        if row['gap'] in ('U001','U011'):
            assert row['status'] == 'answered' and 'PLAYER-033' in row['refs'], 'Destruction queue requires the specific owner answer'
    out = ROOT / 'artifacts/mechanics/current-rules-verification.json'
    report=dict(result='PASS', rules=len(source),
        current_gap_groups=len(data['current_unresolved']), current_open_subitems=data['current_open_subitems'],
        coverage=[dict(id=g['id'], open_items=g['open_items']) for g in data['current_unresolved']],
        source_hashes=data['source_hashes'], complete_core_mechanics=False)
    payload=json.dumps(data,ensure_ascii=False,indent=2)+'\n'
    lines=['# 当前机制裁定与缺口（生成文件）','','来源：所有者裁定（视为官方）。官方卡池绑定218，不自动声称当前游戏版本同步。历史机制索引的未决项以本表为准。','']
    for row in data['rules']:
        lines += ['## '+row['id'], '', '原话：'+row['owner_answer_verbatim'], '', '采用范围：'+row['effect'], '', '适用：'+row['applies_to'], '', '来源：'+row['source_file']+' '+row['source_pointer']+' sha256='+row['source_sha256'], '']
        if row['superseded_by']:
            lines += ['历史裁定已由 '+row['superseded_by']+' 取代。','']
    lines += ['## 当前缺口','']
    for gap in data['current_unresolved']:
        lines += ['- '+gap['id']+'（'+gap['kind']+'，Codex / '+gap['target_item']+'）：'+'；'.join(gap['open_items'])]
    md='\n'.join(lines)+'\n'
    report['artifact_hashes']={
        'data/mechanics/current-rules-v218.json':hashlib.sha256(payload.encode('utf-8')).hexdigest(),
        'data/mechanics/当前机制裁定.md':hashlib.sha256(md.encode('utf-8')).hexdigest()}
    write_bundle({ROOT/'data/mechanics/current-rules-v218.json':payload,
                  ROOT/'data/mechanics/当前机制裁定.md':md,
                  out:json.dumps(report,ensure_ascii=False,indent=2)+'\n'})
    return read('artifacts/mechanics/current-rules-verification.json')


def next_actions(library=None):
    data=build(library)
    active={g['id']:g for g in data['current_unresolved']}
    return {g['id']: ('Codex核实：'+'；'.join(active[g['id']]['open_items'])+'。取得独立规则依据后建立初态/动作/预期并执行本地回归，保存原文、哈希和差异；不等待客户端。'
                     if g['id'] in active else '按现行范围决定取消或采用非阻塞规则；保留历史，不恢复客户端取证。')
            for g in (library or read(LIBRARY))['unresolved']}


def save_followups(session='codex-item0017-20261008', data=None):
    import sys
    sys.path.insert(0,str(ROOT/'collab-system/platform'))
    import core
    data=data or build()
    active={g['id']:g for g in data['current_unresolved']}
    actions=next_actions()
    import followups, workpool
    for old in read(LIBRARY)['unresolved']:
        gap=active.get(old['id'])
        row=dict(
            id='ITEM-0017-'+old['id'],item_id='ITEM-0017',points=[1],route='dependency' if gap else 'boundary',
            target_item=('ITEM-0022' if old['id']=='U008' else 'ITEM-0020') if gap else 'ITEM-0017',
            status='open' if gap else 'resolved',owner='Codex',
            resolution_evidence='' if gap else 'docs/tasks/2026-10-07-撤销客户端验收与用户官方报告口径.md；docs/tasks/2026-10-08-ITEM-0017-裁定覆盖研究.md；artifacts/mechanics/current-rules-verification.json',
            gap='；'.join(gap['open_items']) if gap else '旧客户端要求取消或旧冲突按攻击两次口径采用，不再阻塞',
            solution='采用已归档官方条文及所有者官方裁定；只在来源直接覆盖范围内落地，未知拒绝',
            next_action=actions[old['id']],
            verification='python -X utf8 tools/mechanics/current_rules.py verify；来源明确后输入具名初态与动作，独立预期核对状态/事件/伤害/资源，保存输入输出和源哈希',
            reason='2026-10-08裁定覆盖审计；历史unresolved不是当前验收缺口；不恢复客户端方向',
            evidence='docs/tasks/2026-10-08-ITEM-0017-裁定覆盖研究.md；artifacts/mechanics/current-rules-verification.json')
        # 用最新 revision 做一次原子 upsert，避免并发写工作项池时的修订冲突
        records = [r for r in followups.load(str(ROOT))['records'] if r['id'] != row['id']] + [row]
        followups.save(str(ROOT), records, core.registry(),
                       expected_revision=workpool.status(str(ROOT))['revision'])


def record_verdict(session='codex-item0017-20261008'):
    import sys
    sys.path.insert(0,str(ROOT/'collab-system/platform'))
    import core
    # 已完成项不得被历史工具回写为「待验证」（ITEM-0096-POOL-REVISION-CALLERS）
    item = next((row for row in core.registry() if row.get('id') == 'ITEM-0017'), None)
    if item and item.get('status') == '完成':
        return build()
    data=build()
    base_tests=read('artifacts/mechanics/tests.json')
    current_tests=read('artifacts/mechanics/current-rules-tests.json')
    if base_tests.get('result')!='PASS' or base_tests.get('library_version')!=data['library_version']:
        raise ValueError('Record requires passing library tests for the current build')
    if current_tests.get('result')!='PASS' or current_tests.get('source_hashes')!=data['source_hashes']:
        raise ValueError('Record requires passing current-rule tests for the current sources')
    active={g['id']:g for g in data['current_unresolved']}
    save_followups(session, data)
    core.record_verdict(dict(id='ITEM-0017',status='待验证',origin_session=session,results=[
        dict(index=1,result='fail',note=str(len(data['rules']))+'条所有者官方裁定已进入当前查询；'+str(len(active))+'个当前缺口组仍含未覆盖规则或逐卡实现，详见current-rules-verification.json；客户端要求已取消'),
        dict(index=2,result='pass',note='官方218全卡池原始效果/属性/衍生关系的索引和往返核查通过；新裁定不修改官方卡池，不把索引当执行语义'),
        dict(index=3,result='pass',note='旧证据链与当前裁定原文/哈希/历史文本漂移拒绝/未知查询可重跑；文件依据与差量回滚记录齐备')],
        note='当前缺口：反制亡计排序、冲击/伏击边界、计数重置、晋升与转换继承、候选及满线、反击例外、重复闪击、终局检查和逐卡执行；由Codex按独立规则建立本地场景，未覆盖依据不猜测。'))
    return data


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('command', choices=['verify','query'])
    parser.add_argument('key', nargs='?')
    args=parser.parse_args()
    result=verify() if args.command=='verify' else query(args.key)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result.get('status')=='unknown':
        raise SystemExit(2)
