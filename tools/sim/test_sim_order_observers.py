"""「使用指令」观察者的会话层回归（第三十一批；第四十五批与第二把尺同源）。

**接线**：match_session._attempt 的守卫由 blanket（场上有任何单位就拒绝）改为逐张判定；
命中「（友方|敌方）使用指令时/后」者放行，并在指令**结算之后**调用 event_hooks.on_order_played 广播。

**安全边界**：含「反制」的一律仍拒绝；**仍未接线的从句头**（「…时，」／「…后，」）仍拒绝——
用 `1005th_rifles`「被敌方指令指向时，抽 1 张牌。」守住（它是**指令连锁**且未接线）。
**第四十五批**：逐卡规则层已接线的卡（`card_rule_layer.wired_card_ids`，与第二把尺同一派生源）
不再阻塞；此前用 `kanazawa_regiment` 当反例，但它已接线，反例改用上面的 1005th_rifles。
"""
import sys
import pathlib as _pathlib
import unittest

sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))

from match_session import SimulationSession                       # noqa: E402
from match_session import _ORDER_CHAIN_CLAUSE_RE                  # noqa: E402

ORDER = 'production_order'


def _play(order_card, board_unit):
    sim = SimulationSession({'self': {'hand': [order_card], 'cp': 12, 'support': [board_unit]}})
    inst = sim.observe('self')['players']['self']['hand'][0]['inst']
    return sim.execute('self', {'kind': 'play_order', 'inst': inst, 'choice': 0})


class OrderObserverTests(unittest.TestCase):
    def test_friendly_order_observer_fires_when_own_side_plays(self):
        result = _play(ORDER, '1st_gurkha_rifles')
        self.assertTrue(result['ok'], '场上有已接线的观察者时应放行打出指令')
        fired = [(t['template'], t['result'].get('ok')) for t in result.get('order_triggers') or []]
        self.assertEqual(fired, [('attack_delta', True)], '友方使用指令时 → 应触发 attack_delta')

    def test_enemy_order_observer_does_not_fire_on_own_play(self):
        result = _play(ORDER, 'j2m_raiden')
        self.assertTrue(result['ok'])
        self.assertEqual(result.get('order_triggers') or [], [],
                         '敌方使用指令时 → 自己打出指令时不得触发（方向必须正确）')

    def test_unhandled_clause_still_blocks(self):
        """仍未接线的**指令连锁**从句头（被敌方指令指向时）必须继续拒绝。"""
        result = _play(ORDER, '1005th_rifles')
        self.assertFalse(result['ok'], '未接线从句头（被敌方指令指向时）仍必须拒绝')
        self.assertIn('指令连锁触发尚未接入', result['reason'])

    def test_wired_leave_board_card_no_longer_blocks_orders(self):
        """第四十五批：逐卡规则层已接线的卡不再阻塞——与第二把尺同一个派生源。"""
        from card_rule_layer import wired_card_ids
        from facts import CardFacts
        self.assertIn('kanazawa_regiment', wired_card_ids(CardFacts()))
        result = _play(ORDER, 'kanazawa_regiment')
        self.assertTrue(result['ok'], '金泽联队的离场触发已接线，打出指令不应再被阻塞')

    def test_wired_card_still_blocks_when_a_counter_is_on_board(self):
        """安全边界不变：含「反制」的一律仍拒绝（counter 未建模）。"""
        result = _play(ORDER, 'hms_sceptre')
        self.assertFalse(result['ok'], '反制未建模时不得放行')

    def test_order_chain_clause_heads_still_block(self):
        """第四十七批（L1）：**打牌类**从句头仍必须拒绝——四种真实形状各取一例。"""
        for card_id in ('1005th_rifles',        # 被敌方指令指向时
                        't3485',                # 被敌方指令指向时（同类第二例）
                        'crusader_mk_ii',       # 友方使用英国指令时
                        '22nd_marines',         # 使用海军牌时
                        '1081st_smolensk',      # 友方使用“爆破”时（引文卡名）
                        'katzmann_regiment'):   # 友方使用卡牌时
            result = _play(ORDER, card_id)
            self.assertFalse(result['ok'], '%s 的打牌类从句头未接线，必须仍拒绝' % card_id)
            self.assertIn('指令连锁触发尚未接入', result['reason'])

    def test_non_order_clause_heads_no_longer_block(self):
        """与打牌无关的从句头（行动后／回合开始…）不该再锁死指令。"""
        for card_id in ('102_grenadier',        # 行动后，升为老兵。
                        '101st_bezhitsa',       # 友方回合开始时，…
                        '109th_combat_engineers'):   # 其他友方单位移至前线时，…
            result = _play(ORDER, card_id)
            self.assertTrue(result['ok'],
                            '%s 的触发不可能由打出指令引起，不该阻塞（理由：%s）'
                            % (card_id, result.get('reason')))

    def test_session_blocking_surface_is_quantified(self):
        """把阻塞面钉成数字：只挡打牌类从句头后，可从 389 张降到两位数。"""
        import re as _re
        from facts import CardFacts as _CardFacts
        import event_hooks as _eh
        from card_rule_layer import wired_card_ids
        facts = _CardFacts()
        clause = _re.compile(r'^\s*[^，。]{1,18}?(?:时|后)\s*[，,]')
        wired = wired_card_ids(facts)
        blocked = []
        for cid, card in facts.catalog.cards.items():
            text = (card.get('effect') or '').strip()
            if not clause.match(text) or '反制' in text or cid in wired:
                continue
            if _eh.FRIENDLY_ORDER_RE.match(text) or _eh.ENEMY_ORDER_RE.match(text):
                continue
            if _ORDER_CHAIN_CLAUSE_RE.search(text):
                blocked.append(cid)
        self.assertLessEqual(len(blocked), 40,
                             '打牌类从句头应只有两位数（实测 25 张量级）')
        self.assertGreaterEqual(len(blocked), 15, '不得把真连锁也放行掉')
        self.assertIn('1005th_rifles', blocked)
        self.assertNotIn('102_grenadier', blocked)


if __name__ == '__main__':
    unittest.main(verbosity=2)
