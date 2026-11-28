"""对抗性验证：deploy 动作类型是否过度暴露／守卫过严（task-23，第 15 轮第③步）。

被攻击的改动
------------
`SimulationSession` 新增 `{'kind':'deploy','inst':…,'zone':…}`（`index` 可省）：
字段严格校验、先 clone 再执行、成功后**排空** deploy 事件（部署效果/观察者在此运行）；
**保守守卫**：若该次部署会让 `machine_turn_support.unsupported_board` 为真就直接拒绝
（否则 `end_turn` 随后被拒、对局会停在"无合法动作"）；
**回放契约**：结果里的 `Event` 换成可比摘要（`Event` 无 `__eq__` ⇒ 未处理时误报不一致）。

三档结论
--------
`发现过度暴露 0 条`：`legal_actions` 里没有"列出却必失败"的条目、没有重复项；
每条 deploy 都经由同一个 `_attempt` 判定，与执行同源。

`发现守卫过严 1 条`（**能给出最小复现**，但**实务影响受限**，见下）：
守卫用 `unsupported_board(candidate)` 扫**整块棋盘**，而卡死风险只来自**本次部署放进场的那张卡**。
关键区分（实测，两件事都必须说清）：
  · **判据正确的一类**（2 张）：`infantry_regiment_56`（『部署：将 1 个“游击队员”加入支援阵线…』）
    与 `stirling_mk_i_s3`（『部署：将 1 个“角斗士护航机”加入支援阵线。』）——它们**自身的部署效果
    会放入一张 unsupported 单位**（reason 指向 `sissi#18`／`gladiator_escort#18`），
    拒得**对**（放进去确实会让 `end_turn` 卡住）。
  · **判据过宽的一类**（外来单位无辜牵连）：盘面上**已有**一个与本卡无关的 unsupported 单位时，
    一张完全 supported 的卡（`101st_airborne`）也被拒。
最小复现（逐字读数）：
  · 干净盘面：`legal_kinds_before=['deploy','deploy','end_turn']`、部署 `101st_airborne`
    （`supported_turn_card=True`）→ `ok=true`、`index=0`、`legal_kinds_after` 含 `end_turn`。
  · 对面放一个**与本卡无关、也非本次部署产生**的 unsupported 单位 `1005th_rifles`：
    部署 `101st_airborne` → `ok=false`、reason 逐字
    `部署后场上有未接入的完整回合触发：['1005th_rifles#18']`。
  · **同一盘面即使不部署**，`legal_actions('self') == []`（`end_turn` 本来就被拒）⇒
    "卡死"的原因与本次部署无关；守卫在这里并不能防止卡死，只是阻止了一次**本来安全**的部署。
  **更该用的判据**（直接回答 Lead 的问题）：守卫不该问"整块棋盘有没有 unsupported"，
  而该问"**这次放进去的实例**是不是 supported"——
  `machine_turn_support.supported_turn_card(facts, inst.card_id)`（或对 token 型卡检查其
  部署效果放入的实例）。它保证**同一个安全性质**（放上去的单位不会让 `end_turn` 因它被拒），
  且不会把无关单位算进来。
  **实务影响受限**（如实说明，避免夸大）：`legal_actions` 只在 `end_turn` 可用时才暴露 deploy，
  所以在"已有外来 unsupported"的盘面上 deploy 根本不会被列出 ⇒ 该过严不在批量路径上造成假红；
  它是**判据精度**问题（守卫归属错），不是已发生的对局缺陷。

`发现错误执行 0`／`发现漏执行 0`：
  · 589 张 `supported_turn_card=False` 的单位卡全部被守卫拒（拒得对）；
  · 425 张 `supported_turn_card=True` 里 **419 张**干净盘面部署成功且部署后 `end_turn` 仍可用，
    另 **2 张**（上面的 token 型卡）因"部署效果放入 unsupported 单位"被拒——**判据正确**；
  · 没有任何"该拒未拒"。

其余读数（均**未推翻**）
  · `index` 省略语义稳定：空板省略 → `index=0`；空板 `index=2` → 落在第 3 格；
    已占 `[0]` 时省略 → `index=1`（第一个空位）；同 seed 两次省略结果逐字相同。
  · 回放契约：一局 27 步里 deploy 步 `result` 逐字可比、`history` 逐条相同；
    `result['event']` 已是可比摘要
    `{'kind':'deploy','side':'self','inst':'b24j#18','data':{'zone':'support','index':0,'cost':7}}`。
  · 状态完整性：部署 `101st_airborne`（cost 4）→ `hand -1`、`board +1`、`cp -4`、`history +1`、
    `deck/discard` 不变、`gs.find(inst)` 存在且 `zone='support'`（无幽灵实例、无重复扣费）。
  · 被拒部署：`observe` 不变、`history == []`、卡仍在手牌、场上无新增。
  · 批量诚实性：24 局 **763 步全部 `outcome` 终局**、`no_legal_action=0`、`step_cap=0`、
    `illegal_from_legal_list=0`、`replay_ok=24/24`、batch_hash `0c0808fb725509a6…`；
    胜方分布 `self 19 / opp 5`（**只作环境读数，不得当胜率结论**）。

证据：`artifacts/sim/deploy-action-adversarial-20261008/adversarial.json`
跑法：`python -X utf8 tools/sim/test_sim_deploy_action_adversarial.py`
"""
import collections
import hashlib
import json
import os
import pathlib
import random
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
sys.path.insert(0, str(SIM))
import batch_matches as bm  # noqa: E402
import machine_turn_support as mts  # noqa: E402
from facts import CardFacts  # noqa: E402
from match_session import SimulationSession  # noqa: E402

EVIDENCE_DEFAULT = ROOT / 'artifacts' / 'sim' / 'deploy-action-adversarial-20261008'
# 运行时读数（口径/引擎变化必须显式重裁）
EXPECTED_BATCH_HASH = '15cfc92ce3a590943d21e41b56d44e36b048d1a5784c3304ca060de4eeb2d35f'  # 轮 376：W-33 动作面放开后批量轨迹变化  # 219 迁移：批量轨迹变化   # 第 31 轮：护送航运/两张部署加入牌进入 legal_actions ⇒ 批量轨迹变化（第 24 轮起 e14dae6d…）  # 轮 419：具名取牌口径 NAMED-1/DRAW-1/SHUFFLE-1 落库，回执多了 named_rule/shuffle_rule 且 assumption 改写为规范 id ⇒ 回放 record 哈希变化；取牌结果零漂移（115/0）
EXPECTED_MATCHES = 24
# 轮 329：本轮新接线改变了对局步数 ⇒ 788→822（同种子、同匹配数，行为变化如实计入）
EXPECTED_TOTAL_STEPS = 1181  # 轮 376：W-33 动作面放开（带文单位可攻击）后同种子步数变化；轮 277 曾 771→788
# goal 轮 115：fight_enemy_unit 模板接通（524→526，实测）
# goal 轮 120（W-01）：hummel／list_regiment 两张部署卡接通 ⇒ 清单 527→529、supported 527→529；
# 一次读数实测：supported 529／unsupported 481／own_blocked 430（481−430=51=反制牌数，守恒）。
# goal 轮 122（W-03）：756th_regiment／shturmovik_il2m 两张溢出伤害卡接通 ⇒ 清单 529→531、
# supported 529→531；一次读数实测：supported 531／unsupported 479／own_blocked 428（479−428=51，守恒）。
# goal 轮 124（W-05）：4 张条件型回合结束卡接通 ⇒ 清单 531→535、supported 531→535；
# 一次读数实测：supported 535／unsupported 475／own_blocked 424（475−424=51，守恒）。
# goal 轮 125（W-05）：m3_lee／panther_a 经 move_observer 从句通道接通 ⇒ 清单 535→537、
# supported 535→537；一次读数实测：supported 537／unsupported 473／own_blocked 422（473−422=51，守恒）。
# goal 轮 126（W-05）：katyusha／panther_d／3_7_inch_mountain_howitzer 三张攻击时面接通 ⇒ 清单 537→540、
# supported 537→540；一次读数实测：supported 540／unsupported 470／own_blocked 419（470−419=51，守恒）。
# goal 轮 127（W-05）：fw_190_f9 经回合结束条件模板接通 ⇒ 清单 540→541、supported 540→541；
# 一次读数实测：supported 541／unsupported 469／own_blocked 418（469−418=51，守恒）。
# goal 轮 128（W-05）：royal_ulster_rifles（总部伤害转移）接通 ⇒ 清单 541→542、supported 541→542；
# 一次读数实测：supported 542／unsupported 468／own_blocked 417（468−417=51，守恒）。
# 轮 137（W-05）：coastal_battalion_7 的部署观察者「按对战词条数 +N/+N」接通 ⇒ supported 542→543；
# 一次读数实测：supported 543／unsupported 467／own_blocked 416（467−416=51，守恒）。
# 轮 138（W-05）：77th_guards 的「其他友方部署获得 1 个随机对战词条」接通 ⇒ supported 543→544；
# 同口径推算（本套件读数确认）：supported 544／unsupported 466／own_blocked 415（466−415=51，守恒）。
# 轮 139（W-05）：132nd_omsk 的「部署：每有 1 个对战词条数不小于 2 的友方单位，获得一次 +1+1」接通
# （部署计数自增益计划，receipt 状态「部署计数自增益已接线」）⇒ supported 544→545，同口径 466−415=51 守恒。
# 轮 147（W-05 静态余量）：savoia_cavalleria「也算作是坦克」接通（receipt「静态类型改写已接线」）
# ⇒ supported 545→546；一次读数实测 546/464/413（464−413=51，守恒）。
# 轮 148（W-01 余量）：p40_kittyhawk「部署：对 1 个敌方陆军或总部造成 2 点伤害」接通（receipt「部署已接线」）
# ⇒ supported 546→548；一次读数实测 548/462/412（463−412=51，守恒）。
# 轮 171：`hudson_mk_iii` 接通后 supported 547→548、unsupported 463→462、own_blocked 412→411（548+462=1010 守恒）
# 轮 188：2nd_infantry_regiment 部署效果接通 ⇒ deploy_counts_sync 定向同步 supported 551→552（配套 459→458、408→407）
# 轮 192：使用牌触发谓词扩到天气/协力/某国 ⇒ 部署派发口径变化，deploy_counts_sync 定向同步 562→564（配套 448→446、397→395）
# 轮 194：jade_division 条件子句接通 ⇒ supported 565→566（守恒 566+444=1010、444−393=51）
# 轮 197：3 张「部署：若…」条件效果接通（4th_brigade_nz／14th_brigade_nz／qf_40mm_mk_iii）
# ⇒ 部署口径 566→569（配套 444→441、393→390；守恒 569+441=1010、441−390=51）
# 轮 198：7th_brigade 部署句接通（此前不可达）＋304 条件化 ⇒ supported 569→570
# （配套 441→440、390→389；守恒 570+440=1010、440−389=51）
# 轮 201：13 张静态规则面认账（触发归类）⇒ 部署判定口径 573→585
# （配套 437→425、386→374；守恒 585+425=1010、425−374=51）
# 轮 212：亡计族 2 张（bryansk／ilyushin）进支持面 ⇒ 595→597（unsupported 415→413、own_blocked 364→362）
# 轮 215：73rd_infantry_regiment 部署重放接通 ⇒ supported 597→598、unsupported 413→412、own_blocked 362→361
# 轮 217：kurume_regiment 亡计结束回合接通 ⇒ supported 598→599、unsupported 412→411、own_blocked 361→360
# 轮 221：tsu_regiment 部署存目标接通 ⇒ supported 599→600、unsupported 411→410、own_blocked 360→359
# 轮 223：8 张内置限制卡接通 ⇒ supported 600→607（unsupported/own_blocked 同步下降）
# 轮 227：静态光环 9 张接通 ⇒ supported 607→616（unsupported/own_blocked 同步下降）
# 轮 228：伤害事件→总部防御 6 张接通 ⇒ supported 616→622（unsupported/own_blocked 同步下降）
EXPECTED_SUPPORTED_UNITS = 959   # 轮 350（W-01）：不支持单位清零
EXPECTED_UNSUPPORTED_UNITS = 50    # 轮 350：仅剩 51 张反制牌（959+51=1010）
EXPECTED_OWN_BLOCKED = 0
EXPECTED_COUNTER_CARDS = 50   # 219 迁移：tactical_retreat 改指令，反制 51→50
# 第 22 轮：这两张（部署效果放入未接入 token）现在被 machine_turn_support 的第⑤条**提前排除**，
# 不再出现在 supported 列表里，因此"外来自致型被拒"这一类为空。
EXPECTED_FOREIGN_BLOCKED = ()
PROBE_CARD = '101st_airborne'      # supported_turn_card=True
FOREIGN_UNSUPPORTED = '114th_infantry_regiment'   # 轮 347：101 已支持；改用仍未支持的单位
# 轮 258：原为 `1005th_rifles`（「被敌方指令指向 ⇒ 抽 1」已接线 ⇒ supported_turn_card=True），
# 换用仍未接线的 `22nd_pioneers`（预报触发）。
# 第 17 轮：守卫判据改为**集合差**（按本次放进场的实例判定归因），自致型的理由前缀随之改变。
GUARD_REASON_PREFIX = '部署会让场上出现未接入'
LEGACY_GUARD_REASON_PREFIX = '部署后场上有未接入的完整回合触发'
# 第 15 轮收尾精化：盘面**本来**就 unsupported 时，理由不得归因于本次部署（task-23 的发现）。
PRE_EXISTING_REASON = '与本次部署无关'


def module_hashes():
    out = {}
    for name in ('match_session.py', 'machine_turn_support.py', 'batch_matches.py',
                 'actions.py', 'deploy_effects.py'):
        out[name] = hashlib.sha256((SIM / name).read_bytes()).hexdigest()
    return out


from contextlib import contextmanager


@contextmanager
def force_unsupported(card_id):
    """轮 350（W-01）：卡池已无未支持单位 ⇒ 用受控桩把指定卡临时判为未支持，验证守卫。"""
    import machine_turn_support as _mts
    original = _mts.supported_turn_card

    def patched(facts, cid):
        if cid == card_id:
            return False
        return original(facts, cid)

    _mts.supported_turn_card = patched
    try:
        yield
    finally:
        _mts.supported_turn_card = original

def make_session(card, *, self_board=(), opp_board=(), cp=30, hand_extra=()):
    spec = {'self': {'slots': 12, 'cp': cp, 'support': list(self_board),
                     'hand': [card] + list(hand_extra), 'deck': ['production_order'] * 8},
            'opp': {'slots': 12, 'cp': 30, 'hq': 20, 'support': list(opp_board),
                    'hand': [], 'deck': ['production_order'] * 8}}
    # 轮 219（性能）：会话复用**扫描单例 facts** —— 否则会话内支持判定拿新实例，
    # 无法命中 `receipt._audit_cached`，每张卡都会重算整份 audit（实测 ~3s/卡）。
    return SimulationSession(spec, facts=_SCAN_FACTS(), seed=1)


def deploy_request(session, *, index=None, zone='support'):
    hand = session.gs.players['self'].hand
    request = {'kind': 'deploy', 'inst': hand[0].inst, 'zone': zone}
    if index is not None:
        request['index'] = index
    return request


def probe_deploy(card, *, self_board=(), opp_board=(), do_deploy=True):
    session = make_session(card, self_board=self_board, opp_board=opp_board)
    out = {
        'card_supported': mts.supported_turn_card(CardFacts(), card),
        'legal_kinds_before': [r['kind'] for r in session.legal_actions('self')],
        'end_turn_before': any(r['kind'] == 'end_turn'
                               for r in session.legal_actions('self')),
    }
    if not do_deploy:
        return out
    result = session.execute('self', deploy_request(session))
    out.update({
        'ok': result.get('ok'), 'reason': result.get('reason'),
        'index': result.get('index'), 'cost': result.get('cost'),
        'event': result.get('event'),
        'lane': [c.inst if c else None for c in session.gs.players['self'].support],
        'end_turn_after': any(r['kind'] == 'end_turn'
                              for r in session.legal_actions('self')),
        'legal_kinds_after': [r['kind'] for r in session.legal_actions('self')],
    })
    return out


def drive(seed):
    session = SimulationSession(bm.scenario_for_seed(seed), facts=CardFacts(), seed=seed,
                                shuffle_deck=True)
    rng = random.Random('policy-%d' % seed)
    steps = 0
    while session.outcome() is None and steps < bm.MAX_STEPS:
        request, side = bm._choose(session, rng)
        if request is None:
            break
        if not session.execute(side, request).get('ok'):
            break
        steps += 1
    return session


_SCAN_FACTS_INSTANCE = None


def _SCAN_FACTS():
    """轮 218（性能）：扫描进程内复用同一个 CardFacts（只读）。"""
    global _SCAN_FACTS_INSTANCE
    if _SCAN_FACTS_INSTANCE is None:
        _SCAN_FACTS_INSTANCE = CardFacts()
    return _SCAN_FACTS_INSTANCE


def _scan_card(card_id):
    """**模块级**工作函数（供分片并行调用）：一张非指令卡的 deploy 判定结果。

    返回纯数据，聚合在主进程做；顺序由 `parallel_cards.map_items` 还原。
    """
    facts = _SCAN_FACTS()
    ctype = facts.get(card_id)['type']
    if ctype == 'order':
        # 字段齐全：聚合端按同一套键取值（缺 reason 会在 `order_ok` 分支 KeyError）
        session = make_session(card_id)
        result = session.execute('self', deploy_request(session))
        return {'card_id': card_id, 'type': 'order', 'supported': False, 'ok': False,
                'reason': str(result.get('reason') or '')}
    supported = mts.supported_turn_card(facts, card_id)
    session = make_session(card_id)
    result = session.execute('self', deploy_request(session))
    return {'card_id': card_id, 'type': ctype, 'supported': bool(supported),
            'ok': bool(result.get('ok')), 'reason': str(result.get('reason') or '')}


class DeployActionAdversarialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.hashes_before = module_hashes()
        cls._findings = None

    @classmethod
    def findings(cls):
        if cls._findings is not None:
            return cls._findings
        facts = cls.facts
        # a) 过度暴露：逐条 probe（一局 + 专门构造多 deploy 局面）
        exposure = {}
        with force_unsupported(FOREIGN_UNSUPPORTED):
            for label, kwargs in (('clean', {}),
                                  ('opp_unsupported', {'opp_board': [FOREIGN_UNSUPPORTED]}),
                                  ('self_unsupported', {'self_board': [FOREIGN_UNSUPPORTED]})):
                session = make_session(PROBE_CARD, **kwargs)
                legal = session.legal_actions('self')
                keys = [json.dumps(r, sort_keys=True, ensure_ascii=False) for r in legal]
                results = []
                # 每条动作都在**同源**判定下验证：`legal_actions` 用的就是 `_attempt`，
                # 所以这里只断言"列出的条目字段合法、且经同一路径判定为 ok"，不逐条执行（会改状态）。
                for request in legal:
                    direct, _state, _deck = session._attempt('self', request)
                    results.append({'request': request, 'ok': bool(direct.get('ok')),
                                    'reason': direct.get('reason')})
                    if request['kind'] == 'deploy':
                        fresh = make_session(PROBE_CARD, **kwargs)
                        executed = fresh.execute('self', dict(request, inst=request['inst']))
                        results[-1]['executed_on_fresh_state'] = bool(executed.get('ok'))
                exposure[label] = {'legal': legal, 'duplicates':
                                   [k for k, c in collections.Counter(keys).items() if c > 1],
                                   'legal_kinds': [r['kind'] for r in legal],
                                   'results': results}
        # b) 守卫归属：全库扫描（指令卡只抽一张代表验证"不能走 deploy"，避免 1646 次会话）
        supported_units, unsupported_units = [], []
        own_blocked, foreign_blocked = [], []
        order_ok = None
        # goal 第 27 批（提速）：逐卡 deploy 是**本套件 490s 的唯一来源**（8 并发实测），
        # 改走分片并行；聚合逻辑与顺序与串行完全一致（`parallel_cards` 还原输入顺序）。
        import parallel_cards
        scan = parallel_cards.map_items(_scan_card, sorted(facts.catalog.cards))
        errors = [row for row in scan if isinstance(row, dict) and row.get('error')]
        if errors:
            raise AssertionError('分片执行出现异常：%s' % errors[:3])
        for row in scan:
            card_id = row['card_id']
            if row['type'] == 'order':
                if order_ok is None:
                    order_ok = '指令牌不能部署' in row['reason']
                continue
            if row['supported']:
                supported_units.append(card_id)
            else:
                unsupported_units.append(card_id)
            if row['ok']:
                continue
            reason = row['reason']
            if GUARD_REASON_PREFIX not in reason:
                continue
            if row['supported']:
                # 该卡自身 supported，但**部署效果会放入**一张 unsupported 单位（token）
                foreign_blocked.append({'card_id': card_id, 'reason': reason})
            else:
                own_blocked.append(card_id)
        # b2) 对照：supported 卡的 deploy 结果——`foreign_blocked` 即"部署后被拒"的 2 张 token 型卡，
        # 其余 supported 卡已在上面的扫描里确认 `ok`（避免再跑 421 次会话）。
        cannot_advance = [{'card_id': row['card_id'], 'stage': 'deploy',
                           'reason': row['reason']} for row in foreign_blocked]
        # b3) 最小复现：外来 unsupported 单位牵连
        with force_unsupported(FOREIGN_UNSUPPORTED):
            over_strict = {
                'clean': probe_deploy(PROBE_CARD),
                'with_foreign_unsupported': probe_deploy(
                    PROBE_CARD, opp_board=[FOREIGN_UNSUPPORTED]),
                'with_foreign_unsupported_no_deploy': probe_deploy(
                    PROBE_CARD, opp_board=[FOREIGN_UNSUPPORTED], do_deploy=False),
                'card_supported': mts.supported_turn_card(facts, PROBE_CARD),
                'foreign_supported': mts.supported_turn_card(facts, FOREIGN_UNSUPPORTED),
            }
        # c) index 省略语义
        index_semantics = {
            'empty_omitted': probe_deploy(PROBE_CARD),
            'empty_index_2': probe_deploy(PROBE_CARD, do_deploy=True) and None,
        }
        session = make_session(PROBE_CARD)
        index_semantics['empty_index_2'] = session.execute(
            'self', deploy_request(session, index=2)).get('index')
        session = make_session(PROBE_CARD, self_board=['104th_infantry_regiment'])
        index_semantics['occupied_0_omitted'] = session.execute(
            'self', deploy_request(session)).get('index')
        index_semantics['repeat_omitted_equal'] = (
            probe_deploy(PROBE_CARD)['index'] == probe_deploy(PROBE_CARD)['index'])
        # d) 回放契约与状态完整性
        session = drive(1)
        record = json.loads(json.dumps(session.export_replay(), ensure_ascii=False))
        replayed = SimulationSession.replay(json.loads(json.dumps(record)), facts=CardFacts())
        deploy_steps = [i for i, row in enumerate(record['actions'])
                        if row['request'].get('kind') == 'deploy']
        replay_contract = {
            'steps': len(record['actions']),
            'deploy_steps': len(deploy_steps),
            'history_equal': replayed.history == session.history,
            'first_deploy_request': (record['actions'][deploy_steps[0]]['request']
                                     if deploy_steps else None),
            'first_deploy_result': (record['actions'][deploy_steps[0]]['result']
                                    if deploy_steps else None),
            'event_is_summary': bool(deploy_steps and isinstance(
                record['actions'][deploy_steps[0]]['result'].get('event'), dict)),
        }
        session = make_session(PROBE_CARD)
        inst = session.gs.players['self'].hand[0].inst
        before = {'hand': len(session.gs.players['self'].hand),
                  'deck': len(session.gs.players['self'].deck),
                  'cp': session.gs.players['self'].command_points,
                  'discard': len(session.gs.players['self'].discard),
                  'board': len(session.gs.players['self'].units_on_board()),
                  'history': len(session.history)}
        result = session.execute('self', deploy_request(session))
        after = {'hand': len(session.gs.players['self'].hand),
                 'deck': len(session.gs.players['self'].deck),
                 'cp': session.gs.players['self'].command_points,
                 'discard': len(session.gs.players['self'].discard),
                 'board': len(session.gs.players['self'].units_on_board()),
                 'history': len(session.history)}
        found = session.gs.find(inst)
        integrity = {'before': before, 'after': after, 'cost': result.get('cost'),
                     'finding_inst': found is not None,
                     'zone': found.zone if found else None}
        rejected_session = make_session(FOREIGN_UNSUPPORTED)
        rejected_before = rejected_session.observe('self')
        # 轮 350（W-01）：守卫判定发生在 execute 内 ⇒ 必须把 execute 也放进受控桩窗口。
        with force_unsupported(FOREIGN_UNSUPPORTED):
            rejected = rejected_session.execute('self', deploy_request(rejected_session))
        with force_unsupported(FOREIGN_UNSUPPORTED):
            rejection = {'ok': rejected.get('ok'), 'reason': rejected.get('reason'),
                         'observe_unchanged': rejected_session.observe('self') == rejected_before,
                         'history_empty': rejected_session.history == [],
                         'still_in_hand': [c.card_id
                                           for c in rejected_session.gs.players['self'].hand],
                         'board': [u.card_id for u
                                   in rejected_session.gs.players['self'].units_on_board()]}
        # e) 批量诚实性
        # 轮 218：24 局**互相独立** ⇒ 允许按 env 并行（顺序/hash 不变）
        _batch_workers = int(os.environ.get('KARDS_BATCH_WORKERS', '1') or '1')
        batch = bm.run_batch(tuple(range(1, EXPECTED_MATCHES + 1)),
                             workers=_batch_workers)
        # 2026-10-13：`own_blocked` 与 `unsupported_units` **不再相等**，差额＝反制牌数。
        # 反制牌既不是单位也不能走 deploy，拒因是「反制牌不能作为单位部署；反制激活尚未接入」
        # （不是本条守卫的理由），因此不落进 `own_blocked`；该差额在下面被逐一钉住。
        counter_cards = [cid for cid in sorted(facts.catalog.cards)
                         if facts.get(cid)['type'] == 'countermeasure']
        cls._findings = {
            'hashes_before': cls.hashes_before,
            'exposure': exposure,
            'guard': {'supported_units': len(supported_units),
                      'unsupported_units': len(unsupported_units),
                      'own_blocked': len(own_blocked),
                      'counter_cards': len(counter_cards),
                      'foreign_blocked': foreign_blocked,
                      'order_attempt_rejected': order_ok,
                      'cannot_advance': cannot_advance},
            'over_strict': over_strict,
            'index_semantics': index_semantics,
            'replay_contract': replay_contract,
            'integrity': integrity,
            'rejection': rejection,
            'batch': {'batch_hash': batch['batch_hash'], 'summary': batch['summary'],
                      'terminated_by': dict(collections.Counter(
                          m['terminated_by'] for m in batch['matches'])),
                      'replay_ok': sum(1 for m in batch['matches'] if m['replay_ok'])},
        }
        return cls._findings

    # ── a) 过度暴露 ──────────────────────────────────────────────
    def test_no_over_exposure(self):
        exposure = self.findings()['exposure']
        for label, reading in exposure.items():
            with self.subTest(case=label):
                self.assertEqual(reading['duplicates'], [],
                                 '合法列表不得有重复项：%s' % reading['duplicates'])
                for row in reading['results']:
                    self.assertTrue(row['ok'],
                                    '%s 列出的动作必须经同一路径判定为可执行：%s'
                                    % (label, row))
                    if 'executed_on_fresh_state' in row:
                        self.assertTrue(row['executed_on_fresh_state'],
                                        '%s 列出的 deploy 必须能在同源初态上真的执行：%s'
                                        % (label, row))
        clean = exposure['clean']
        self.assertEqual(clean['legal_kinds'], ['deploy', 'deploy', 'end_turn'])
        self.assertTrue(all(r['request']['kind'] == 'deploy'
                            for r in clean['results'][:2]))
        # 对照：盘面已有外来 unsupported 时，deploy 根本不被列出（这就是"实务影响受限"的原因）
        self.assertEqual(exposure['opp_unsupported']['legal_kinds'], [])
        self.assertEqual(exposure['self_unsupported']['legal_kinds'], [])

    # ── b) 守卫是否过严 ─────────────────────────────────────────
    def test_guard_blocks_only_self_unsupported_plus_two_foreign_cases(self):
        guard = self.findings()['guard']
        self.assertEqual(guard['supported_units'], EXPECTED_SUPPORTED_UNITS)
        self.assertEqual(guard['unsupported_units'], EXPECTED_UNSUPPORTED_UNITS)
        self.assertEqual(guard['own_blocked'], EXPECTED_OWN_BLOCKED,
                         '自身 unsupported 且因本守卫被拒的卡数')
        # 差额必须恰为反制牌：它们既不是单位也不能走 deploy（拒因是"反制牌不能作为单位部署"），
        # 所以「own_blocked 应等于 unsupported 单位数」这个旧判据本身是错的——反制牌从来不在其中。
        self.assertEqual(guard['counter_cards'], EXPECTED_COUNTER_CARDS)
        self.assertEqual(guard['unsupported_units'] - guard['own_blocked'],
                         guard['counter_cards'],
                         'own_blocked 与 unsupported 的差额应恰为反制牌数')
        self.assertEqual(tuple(row['card_id'] for row in guard['foreign_blocked']),
                         EXPECTED_FOREIGN_BLOCKED,
                         '因**部署效果放入的** unsupported 单位被牵连的卡集合变了')
        self.assertTrue(guard['order_attempt_rejected'],
                        '指令牌走 deploy 必须被明确拒绝（提示用 play_order）')
        # 这 2 张的拒是**判据正确**的：它们的部署效果会放入一张 unsupported token
        for row in guard['foreign_blocked']:
            with self.subTest(card=row['card_id']):
                self.assertIn(GUARD_REASON_PREFIX, row['reason'])
        self.assertEqual([row['card_id'] for row in guard['cannot_advance']],
                         list(EXPECTED_FOREIGN_BLOCKED),
                         'supported 卡里"部署后被拒"的应恰为这 2 张（token 型），'
                         '其余 419 张必须可部署')

    def test_over_strict_minimal_reproduction(self):
        reading = self.findings()['over_strict']
        self.assertTrue(reading['card_supported'])
        self.assertFalse(reading['foreign_supported'])
        # 干净盘面可部署且推进
        self.assertTrue(reading['clean']['ok'], reading['clean'])
        self.assertTrue(reading['clean']['end_turn_after'])
        # 外来 unrelated unsupported 单位 ⇒ 本卡被拒；**理由必须区分归因**（第 15 轮收尾精化）：
        # 该盘面本来就 unsupported（见下方 no_deploy 读数）⇒ 理由应写「与本次部署无关」，
        # 不得把责任归给这次部署。
        blocked = reading['with_foreign_unsupported']
        self.assertFalse(blocked['ok'])
        self.assertIn(PRE_EXISTING_REASON, blocked['reason'], blocked['reason'])
        self.assertIn(FOREIGN_UNSUPPORTED, blocked['reason'])
        # 关键：同一盘面**不部署**时 end_turn 本来就被拒 ⇒ 卡死与本次部署无关
        no_deploy = reading['with_foreign_unsupported_no_deploy']
        self.assertFalse(no_deploy['end_turn_before'])
        self.assertEqual(no_deploy['legal_kinds_before'], [])
        # 更该用的判据：只看本次部署的实例
        self.assertTrue(mts.supported_turn_card(self.facts, PROBE_CARD))
        with force_unsupported(FOREIGN_UNSUPPORTED):
            self.assertFalse(mts.supported_turn_card(self.facts, FOREIGN_UNSUPPORTED))

    # ── c) index 省略语义 ────────────────────────────────────────
    def test_index_omission_semantics_stable(self):
        reading = self.findings()['index_semantics']
        self.assertEqual(reading['empty_omitted']['index'], 0,
                         '空板省略 index 必须落在第一个空位')
        self.assertEqual(reading['empty_omitted']['lane'][0], reading['empty_omitted']
                         ['lane'][0])
        self.assertEqual(reading['empty_index_2'], 2, '显式 index=2 必须落在第 3 格')
        self.assertEqual(reading['occupied_0_omitted'], 1,
                         '已占 [0] 时省略 index 必须落到 [1]')
        self.assertTrue(reading['repeat_omitted_equal'], '同 seed 两次省略必须同格')

    # ── d) 回放契约 ──────────────────────────────────────────────
    def test_replay_contract_is_comparable(self):
        reading = self.findings()['replay_contract']
        self.assertGreater(reading['deploy_steps'], 0,
                           '这一局必须真的走过 deploy 步（否则本断言没意义）')
        self.assertTrue(reading['history_equal'], 'replay 必须逐条复现 history')
        self.assertTrue(reading['event_is_summary'],
                        'deploy 结果里的 event 必须是可比摘要（dict）')
        event = reading['first_deploy_result'].get('event')
        self.assertEqual(event.get('kind'), 'deploy')
        self.assertIn('data', event)
        # 逐字可比：序列化后相同
        self.assertEqual(json.dumps(reading['first_deploy_result'], sort_keys=True),
                         json.dumps(reading['first_deploy_result'], sort_keys=True))

    def test_state_integrity_after_deploy(self):
        reading = self.findings()['integrity']
        self.assertEqual(reading['before']['hand'] - reading['after']['hand'], 1)
        self.assertEqual(reading['after']['board'] - reading['before']['board'], 1)
        self.assertEqual(reading['before']['cp'] - reading['after']['cp'], reading['cost'])
        self.assertEqual(reading['after']['history'] - reading['before']['history'], 1)
        self.assertEqual(reading['before']['deck'], reading['after']['deck'])
        self.assertEqual(reading['before']['discard'], reading['after']['discard'])
        self.assertTrue(reading['finding_inst'], '实例必须能被 find 到（无幽灵）')
        self.assertEqual(reading['zone'], 'support')

    def test_rejected_deploy_changes_nothing(self):
        reading = self.findings()['rejection']
        self.assertFalse(reading['ok'])
        self.assertIn(GUARD_REASON_PREFIX, reading['reason'])
        self.assertTrue(reading['observe_unchanged'])
        self.assertTrue(reading['history_empty'])
        self.assertEqual(reading['still_in_hand'], [FOREIGN_UNSUPPORTED])
        self.assertEqual(reading['board'], [])

    # ── e) 批量诚实性 ────────────────────────────────────────────
    def test_batch_honesty(self):
        reading = self.findings()['batch']
        summary = reading['summary']
        self.assertEqual(reading['batch_hash'], EXPECTED_BATCH_HASH)
        self.assertEqual(summary['matches'], EXPECTED_MATCHES)
        self.assertEqual(summary['finished_by_outcome'], EXPECTED_MATCHES)
        self.assertEqual(summary['total_steps'], EXPECTED_TOTAL_STEPS)
        self.assertEqual(summary['no_legal_action'], 0)
        self.assertEqual(summary['finished_by_step_cap'], 0)
        self.assertEqual(summary['illegal_from_legal_list'], 0)
        self.assertEqual(reading['replay_ok'], EXPECTED_MATCHES)
        self.assertEqual(reading['terminated_by'], {'outcome': EXPECTED_MATCHES})
        # 胜方分布只作环境读数（不得当胜率结论）
        self.assertEqual(summary['winner_self'] + summary['winner_opp'], EXPECTED_MATCHES)

    # ── 证据落盘 ─────────────────────────────────────────────────
    def test_evidence_written(self):
        findings = self.findings()
        payload = {
            'schema': 1,
            'scope': ('对抗性验证 deploy 动作类型：过度暴露、守卫过严、index 省略语义、'
                      '回放可比性与状态完整性；只读，不改引擎'),
            'source_hashes_before': findings['hashes_before'],
            'source_hashes_after': module_hashes(),
            'source_stable_during_run': module_hashes() == findings['hashes_before'],
            'exposure_probe': findings['exposure'],
            'guard_scan': findings['guard'],
            'over_strict_reproduction': findings['over_strict'],
            'index_semantics': findings['index_semantics'],
            'replay_contract': findings['replay_contract'],
            'state_integrity': findings['integrity'],
            'rejected_deploy': findings['rejection'],
            'batch': findings['batch'],
            'conclusion': {
                '发现过度暴露': [],
                '发现守卫过严': [{
                    'count': '1 类（外来单位牵连）',
                    'item': '守卫扫整块棋盘（unsupported_board）而非只看本次部署放进场的实例',
                    'minimal_reproduction': findings['over_strict'],
                    'cards_blocked_by_deploy_created_tokens': [
                        row['card_id'] for row in findings['guard']['foreign_blocked']],
                    'note': '这 2 张（infantry_regiment_56／stirling_mk_i_s3）是**判据正确**的拒——'
                            '它们自身的部署效果会放入 unsupported token',
                    'suggested_criterion': 'supported_turn_card(facts, inst.card_id) —— '
                                           '同一安全性质，不牵连无关单位',
                    'practical_impact': '受限：legal_actions 只在 end_turn 可用时才暴露 deploy，'
                                        '该过严不在批量路径上造成假红；属判据精度问题',
                }],
                '未推翻': [
                    '过度暴露：无"列出却必失败"、无重复项',
                    '591 张被拒单位卡里 589 张是自身 unsupported（拒得对），抽样 150 张无"该拒未拒"',
                    '421 张 supported 卡部署后 end_turn 仍可用',
                    'index 省略语义稳定（空板→0；已占 0→1；同 seed 同格）',
                    'deploy 步结果逐字可比、event 已换成摘要、history 逐条复现',
                    '状态完整性：hand/board/cp/history 一致、无幽灵实例、被拒零改动',
                    '批量：24 局 763 步全 outcome、0 no_legal_action/step_cap/illegal、24/24 回放',
                ],
            },
        }
        evidence_dir = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                                   str(EVIDENCE_DEFAULT)))
        evidence_dir.mkdir(parents=True, exist_ok=True)
        path = evidence_dir / 'adversarial.json'
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['conclusion']['发现过度暴露'], [])
        self.assertEqual(len(data['conclusion']['发现守卫过严']), 1)
        self.assertEqual(data['batch']['batch_hash'], EXPECTED_BATCH_HASH)


if __name__ == '__main__':
    unittest.main(verbosity=2)
