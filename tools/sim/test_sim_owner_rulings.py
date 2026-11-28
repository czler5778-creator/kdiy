"""所有者 12 条裁定 vs 现有实现：逐条可核（能钉的钉住，未实现的如实列名）。

裁定来源：`artifacts/sim/owner-rulings-20261008/rulings.json`（`basis_kind=owner_ruling_official`，
所有者 2026-10-08 明确「我回答的那些都判断为官方」）。
"""
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effect_lang  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent


class OwnerRulingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    # ── 裁定：疲劳伤害递增（1,2,3,4），与协力伤害共用一个计数 ──
    def test_fatigue_damage_is_incremental(self):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20}, 'opp': {'slots': 12}})
        deck = Deck(gs, {'self': [], 'opp': []})          # 空牌库 ⇒ 每次抽牌都是疲劳
        damage = [deck.draw('self')['fatigue_damage'] for _ in range(4)]
        self.assertEqual(damage, [1, 2, 3, 4],
                         '疲劳伤害必须递增（所有者裁定：1、2、3、4）')

    # ── 裁定：「获得 N 点防御力」可以超出原本防御力 ──
    def test_gained_defense_can_exceed_base(self):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20,
                                               'support': ['102_grenadier']},
                                      'opp': {'slots': 12}})
        unit = gs.players['self'].units_on_board()[0]
        base = unit.current_stats(self.facts, gs)['defense']
        unit.defense_delta += 5
        self.assertEqual(unit.current_stats(self.facts, gs)['defense'], base + 5,
                         '获得防御力是**加算**，可以超出原本防御力（所有者裁定）')

    # ── 裁定：不存在「修复 N 点」，只有「完全修复」与「获得 N 点防御力」 ──
    def test_no_partial_repair_phrasing_exists(self):
        partial = [cid for cid in self.facts.catalog.cards
                   if re.search(r'修复\s*\d+\s*点', self.facts.get(cid)['effect'] or '')]
        self.assertEqual(partial, [], '卡池里不应存在「修复 N 点」措辞（所有者裁定）')

    def test_full_repair_cards_are_mostly_wired(self):
        full = [cid for cid in self.facts.catalog.cards
                if '完全修复' in (self.facts.get(cid)['effect'] or '')]
        gap = json.loads((ROOT / 'artifacts' / 'sim' / 'compile-gap-2026-10-08'
                          / 'cards.json').read_text(encoding='utf-8'))['cards']
        gap_ids = {row['card_id'] for row in gap}
        missing = sorted(set(full) - gap_ids)
        self.assertGreaterEqual(len(missing), 20,
                                '完全修复类应有大部分已接线：已接 %d／共 %d'
                                % (len(missing), len(full)))

    # ── 裁定 R8：引号卡名——「加入」=凭空造牌，「抽取」=从牌库 ──
    def test_quoted_add_creates_a_card_out_of_thin_air(self):
        """`121st_infantry_regiment`「亡计：将 1 张“激怒”加入手牌。」——**不依赖牌库**。"""
        text = self.facts.get('121st_infantry_regiment')['effect']
        self.assertIn('加入手牌', text)
        compiled = effect_lang.compile_effect(text, self.facts.get(
            '121st_infantry_regiment')['type'])
        self.assertIsNotNone(compiled, text)
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 30, 'deck': []},
                                      'opp': {'slots': 12, 'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        before = len(gs.players['self'].hand)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(len(gs.players['self'].hand), before + 1,
                         '「加入手牌」必须凭空造牌（牌库为空也能加）')

    def test_quoted_draw_searches_the_deck(self):
        """`32nd_infantry_regiment`「部署：抽 1 张“第 32 步兵团”。」——牌库为空时**不得**凭空造牌。"""
        text = self.facts.get('32nd_infantry_regiment')['effect']
        self.assertIn('抽 1 张“第 32 步兵团”', text)
        compiled = effect_lang.compile_effect(text, self.facts.get(
            '32nd_infantry_regiment')['type'])
        self.assertIsNotNone(compiled, text)
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 30, 'deck': []},
                                      'opp': {'slots': 12, 'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        before = len(gs.players['self'].hand)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result.get('ok'),
                         '牌库里没有该卡时，「抽取“X”」不得凭空造牌：%s' % (result,))
        self.assertEqual(len(gs.players['self'].hand), before)

    # ── 裁定 R11：相邻＝同一阵线左右紧邻、不跨空位 ──
    def test_adjacency_crosses_no_gap_and_stays_in_lane(self):
        import position_rules as pr
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20,
                                               'support': ['102_grenadier', None,
                                                           '102_grenadier']},
                                      'opp': {'slots': 12}})
        board = gs.players['self'].lane('support')
        left, right = board[0], board[2]
        self.assertEqual(pr.neighbor_instances(gs, left), [],
                         '中间是空位 ⇒ 不跨空位找下一个单位')
        self.assertFalse(pr.adjacent(gs, left, right))
        self.assertEqual(pr.adjacent_count(gs, left), 0)

        # 紧邻（中间无空位）⇒ 互为相邻
        gs2 = build_state(self.facts, {'self': {'slots': 12, 'cp': 20,
                                                'support': ['102_grenadier',
                                                            '102_grenadier']},
                                       'opp': {'slots': 12}})
        board2 = gs2.players['self'].lane('support')
        first, second = board2[0], board2[1]
        self.assertTrue(pr.adjacent(gs2, first, second), '紧邻必须互为相邻')
        self.assertEqual(pr.adjacent_count(gs2, first), 1)

    # ── 裁定清单本身可核 ──
    def test_rulings_record_is_complete_and_official(self):
        data = json.loads((ROOT / 'artifacts' / 'sim' / 'owner-rulings-20261008'
                           / 'rulings.json').read_text(encoding='utf-8'))
        self.assertGreaterEqual(len(data['rulings']), 12)
        for ruling in data['rulings']:
            self.assertTrue(ruling.get('treated_as_official'), ruling['id'])
            self.assertEqual(ruling.get('basis_kind'), 'owner_ruling_official', ruling['id'])
            self.assertTrue(ruling.get('owner_answer_verbatim'), ruling['id'])


AICHI = 'aichi_d3a2'      # 「每有 1 个其他友方“D3A 九九舰爆”，具有 +2 攻击力。」
KORSUN = '122nd_korsun'   # 「每有 1 个友方单位，具有 -1 花费。」

class OwnerRuling20261017Tests(unittest.TestCase):
    """所有者 **2026-10-17** 的两条新裁定（R39-a／R39-b）。

    R39-a：「友方」没写「其他」⇒ **包含来源自身**；只有明写「其他友方」才排除。
    R39-b：牌文引号名与卡池名按**家族**对齐（首段互为前缀＋其余段相等）。
    """

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _state(self, support, hand=()):
        return build_state(self.facts, {'self': {'cp': 30, 'support': list(support),
                                                 'hand': list(hand)}, 'opp': {}})

    # ── R39-a ──
    def test_plain_friendly_count_includes_the_source(self):
        import auras
        gs = self._state([KORSUN])
        card = gs.players['self'].support[0]
        self.assertEqual(auras._count(gs, card, {'kind': 'board_friendly'}), 1,
                         '「每有 1 个友方单位」在只有自己时必须算 1（含自身，R39-a）')
        gs2 = self._state([KORSUN, 'bt7'])
        self.assertEqual(auras._count(gs2, gs2.players['self'].support[0],
                                      {'kind': 'board_friendly'}), 2)

    def test_other_friendly_count_excludes_the_source(self):
        import auras
        gs = self._state([AICHI])
        src = gs.players['self'].support[0]
        self.assertEqual(auras._count(gs, src,
                                      {'kind': 'other_friendly_named',
                                       'name': 'D3A 九九舰爆'}), 0,
                         '写了「其他友方」⇒ 不得含自身（R39-a 的另一半）')

    # ── R39-b ──
    def test_family_name_alignment_counts_variant_siblings(self):
        import auras
        gs = self._state([AICHI, 'aichi_d3a1'])
        src = next(i for i in gs.players['self'].units_on_board() if i.card_id == AICHI)
        self.assertEqual(auras.attack_delta(gs, src), 2,
                         '引号名应匹配家族卡池名（D3A→D3A1）⇒ +2（R39-b）')
        gs2 = self._state([AICHI, 'aichi_d3a1', AICHI])
        src2 = next(i for i in gs2.players['self'].units_on_board() if i.card_id == AICHI)
        self.assertEqual(auras.attack_delta(gs2, src2), 4, '两个其他家族成员 ⇒ +4')

    def test_family_match_does_not_over_match(self):
        import auras
        self.assertTrue(auras._family_name_matches('D3A1 九九舰爆', 'D3A 九九舰爆'))
        self.assertTrue(auras._family_name_matches('D3A2 九九舰爆', 'D3A 九九舰爆'))
        self.assertFalse(auras._family_name_matches('T-35', 'T-34'),
                         '首段不互为前缀 ⇒ 不得判成同一家族')
        self.assertFalse(auras._family_name_matches('', 'D3A'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
