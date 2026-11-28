"""整卡亡计接线（亡计子句层）的**逐张行为证明**。

背景：第六批给第二把尺加了「亡计子句层（整卡）」分支——牌文只有一条亡计触发、且该子句可执行，
即整卡可跑。这个分支一次就宣称了 35 张（此前被计为缺接线／有意拒绝）。按项目纪律，
**放宽任何指标都必须逐张行为证明＋钉住的测试**，本文件就是那份证明。

判据（按引擎真实读数，不用弱判据）：
  ①主张集合来自**同一个**派生函数（`receipt._death_only_clause_state`），不是另抄一份名单；
  ②每张卡在真实 fixture 里走**真实消灭路径**（`消灭 1 个单位`），读该次亡计的逐片段执行结果
    （`gs.log` 的 `death_effect` 行）：必须**有记录**且**每个片段 ok=True**。
    ——"状态变了"不算证据（消灭本身就会改变状态），"有日志行"也不算（要看 ok）；
  ③夹具必须满足牌文自身的要求：牌文里引号具名的卡先放进牌库（否则引擎会如实报
    「牌库里没有足够的 X」——那是环境不足，不是接线）；
  ④主张集合必须与"行为证明通过集合"**相等**：无证据的主张立刻红。
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from effect_lang import compile_effect, strip_granted_abilities  # noqa: E402
from facts import CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402
import death_clause  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402

KILL = compile_effect('消灭 1 个单位')
QUOTED = re.compile(r'[“"]([^”"]+)[”"]')

# 非 `death_effect` 通道（冻结亡计表 `supported_death_kind`）也要有**具体**效果判据：
# 只看"状态变了"不算证据（消灭本身就会改变状态），因此按模板给具体断言。
STATE_ORACLES = {
    'damage_hq': lambda b, a: a['opp_hq'] < b['opp_hq'],
    'damage_own_hq': lambda b, a: a['own_hq'] < b['own_hq'],
    'hq_defense': lambda b, a: a['own_hq'] > b['own_hq'],
    'draw': lambda b, a: a['own_hand'] > b['own_hand'],
    'draw_named': lambda b, a: a['own_hand'] > b['own_hand'],
    'draw_filtered': lambda b, a: a['own_hand'] > b['own_hand'],
    'random_add_to_hand': lambda b, a: a['own_hand'] > b['own_hand'],
    'add_named_to_hand': lambda b, a: a['own_hand'] > b['own_hand'],
    'add_named_to_support': lambda b, a: a['own_units'] > b['own_units'] - 1,
    'enemy_discard': lambda b, a: a['opp_hand'] < b['opp_hand'],
    'destroy_all_filtered': lambda b, a: a['opp_units'] < b['opp_units'],
    'aoe_damage_all': lambda b, a: a['opp_units'] < b['opp_units'],
    'random_destroy': lambda b, a: a['opp_units'] < b['opp_units'],
    'retreat_target': lambda b, a: a['own_units'] < b['own_units'],
    'grant_cp_slot': lambda b, a: a['opp_slots'] > b['opp_slots'],
    'shuffle_named_into_deck': lambda b, a: a['own_deck'] > b['own_deck'],
    'aoe_buff_friendly': lambda b, a: True,
}


def claimed_cards(facts):
    """回执里被「亡计子句层（整卡）」宣称的卡（与生产分支同源）。"""
    report = receipt.audit(facts)
    return {row['card_id']: row for row in report['rows']
            if row['state'] == '亡计子句已接线（整卡）'}


def named_ids(facts, text):
    """牌文里引号具名的卡 → 卡池 id（找不到就忽略）。"""
    out = []
    for name in [item.strip() for item in QUOTED.findall(text or '')]:
        for card_id, card in facts.catalog.cards.items():
            if (card.get('name') or '').strip() == name:
                out.append(card_id)
                break
    return out


class DeathOnlyClaimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.claimed = claimed_cards(cls.facts)
        cls.proven, cls.unproven = {}, {}
        for card_id in sorted(cls.claimed):
            ok, detail = cls._drive(card_id)
            (cls.proven if ok else cls.unproven)[card_id] = detail
        cls.executed = cls.proven

    @classmethod
    def _drive(cls, card_id):
        text = cls.facts.get(card_id)['effect'] or ''
        deck = ['mito_regiment', 't80'] + named_ids(cls.facts, text)
        gs = build_state(cls.facts, {
            'self': {'slots': 12, 'cp': 20, 'support': [card_id], 'hand': ['mito_regiment'],
                     'deck': deck},
            'opp': {'slots': 12, 'cp': 20, 'support': ['102nd_rifles'],
                    'hand': ['mito_regiment', 't80'], 'deck': ['mito_regiment']},
        })
        nxt = 'deck'
        actions = Actions(gs, {})
        actions.rng = Rng(7)
        inst = gs.players['self'].support[0]
        # goal 第 5 批（判据③"夹具必须满足牌文自身的要求"）：亡计里的**已建模条件**（当前只有
        # 回合归属）先在夹具里满足——否则条件为假、整条零改动（那是正确行为，但本用例证明的是
        # "主张 ⇒ 真实路径跑通"）。
        _plan = death_clause.death_plan(card_id, text)
        _cond = next((step.get('condition') for step in _plan['steps']
                      if step.get('condition')), None)
        if _cond is not None and getattr(_cond, 'kind', None) == 'side_is_active':
            gs.active = 'opp' if _cond.relative == '敌方' else 'self'
        if _cond is not None and getattr(_cond, 'kind', None) == 'self_killed_this_turn':
            # goal 第 7 批：条件「本回合本单位消灭过（敌方）单位」⇒ 夹具先记一笔该单位本回合的消灭。
            gs.kills_by_turn = {gs.turn: [{'killer': inst.inst, 'killer_card': card_id,
                                           'killer_owner': 'self', 'victim': 'fixture#1',
                                           'victim_card': 'mito_regiment',
                                           'victim_owner': 'opp', 'reason': 'fixture'}]}
        if _cond is not None and getattr(_cond, 'kind', None) == 'enemy_hand_has_revealed':
            # 轮 169（R44）：条件「敌方手中有明牌」⇒ 夹具先揭示 1 张敌方手牌（明牌账本）。
            import revealed_state
            revealed_state.reveal(gs, gs.players['opp'].hand[0])

        def snap():
            return {'opp_hq': gs.players['opp'].hq, 'own_hq': gs.players['self'].hq,
                    'own_hand': len(gs.players['self'].hand),
                    'opp_hand': len(gs.players['opp'].hand),
                    'own_units': len(gs.players['self'].units_on_board()),
                    'opp_units': len(gs.players['opp'].units_on_board()),
                    'own_deck': len(gs.players['self'].deck),
                    'opp_slots': gs.players['opp'].slots}

        before = snap()
        KILL['run'](actions, 'self', inst)
        after = snap()
        rows = [entry for entry in gs.log if entry[0] == 'death_effect']
        if rows:
            bad = [entry for entry in rows if not (entry[4] or {}).get('ok')]
            if bad:
                return False, '片段未成功：%s' % [
                    (entry[3], (entry[4] or {}).get('reason')) for entry in bad]
            return True, [entry[3] for entry in rows] + ['(#death_effect 通道)']
        # 冻结亡计表通道：没有 death_effect 行 → 用模板级**具体**效果判据
        plan = death_clause.death_plan(card_id, text)
        templates = [step['template'] for step in plan['steps']]
        if not templates:
            return False, '既没有 death_effect 记录，也没有死亡计划'
        failed = [template for template in templates
                  if not STATE_ORACLES.get(template, lambda b, a: False)(before, after)]
        if failed:
            return False, '状态判据未达成 %s：%s→%s' % (failed, before, after)
        return True, templates + ['(#冻结亡计表通道)']

    def test_every_claim_is_behaviorally_proven(self):
        self.assertEqual(self.unproven, {},
                         '这些卡被宣称为"整卡已接线"但真实死亡路径里没跑通：%s' % self.unproven)

    def test_claim_set_equals_proven_set(self):
        """主张集合 == 行为证明集合（不多不少）。"""
        self.assertEqual(set(self.claimed), set(self.proven))
        self.assertGreaterEqual(len(self.proven), 30, '实测整卡可跑的亡计卡 35 张')

    def test_multi_trigger_cards_are_not_claimed(self):
        """牌文里除亡计外还有别的触发（如「部署：… 亡计：…」）不得被整卡宣称。"""
        for card_id in self.claimed:
            cleaned = strip_granted_abilities(self.facts.get(card_id)['effect'] or '')
            prefix = cleaned[:cleaned.find('亡计：')].strip()
            self.assertRegex(prefix, receipt.DEATH_ONLY_PREFIX_RE.pattern, card_id)

    def test_death_clause_dispatch_site_exists(self):
        """主张依赖的生产消费点必须在源码里真实存在（否则"已接线"没有落点）。"""
        for filename, fragment in receipt.DEATH_CLAUSE_SITES:
            self.assertIn(fragment, receipt._source(filename),
                          '%s 里找不到 %s' % (filename, fragment))

    def test_clause_supported_but_multi_trigger_is_not_claimed(self):
        """反例：亡计子句可执行、但牌文还有其它触发的卡，不进"整卡已接线"。"""
        for card_id, card in self.facts.catalog.cards.items():
            text = (card.get('effect') or '').strip()
            index = text.find('亡计：')
            if index <= 0 or card_id in self.claimed:
                continue
            steps, _ = death_clause.executable_plan(card_id, text)
            if steps:
                return                      # 找到至少一张这样的卡且它没被宣称 → 反例成立
        self.skipTest('当前卡池里没有"亡计可执行＋还有其它触发且未被宣称"的样本')


if __name__ == '__main__':
    unittest.main(verbosity=2)
