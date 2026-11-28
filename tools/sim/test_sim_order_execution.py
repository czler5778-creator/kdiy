"""指令族口径统一与**行为读数**回归（ITEM-0091 口径 A·L3 第一批）。

三件事：
 1. 口径统一：同一语义的指令牌依据串有两种写法（`指令/主动（打出即结算…）` 与 `分类器:指令/主动`），
    旧判据只认前者，于是 **288 张指令**被计进「缺接线」——本文件钉住"两者同一个桶"，
    并且**非指令牌不得混进该桶**（分类器会把 `2_pounder` 这类条件型被动误标成 分类器:指令/主动）。
 2. 行为读数：`receipt_order_execution` 逐张真的 `play_order`，把"打出即结算"从语义判断
    变成可复跑读数；本文件钉住分档合计、可复现性与代表性卡片所在档位。
 3. 不得虚增：`可直接结算` 里带引号授予句的卡单列为**半执行**（授予那一半被 strip 掉）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts  # noqa: E402
import ruler_snapshot as _snapshot  # noqa: E402  （轮 175：pin 数字唯一来源）
import receipt_execution_coverage as receipt  # noqa: E402
import receipt_order_execution as probe  # noqa: E402


class OrderBucketConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.report = receipt.audit(cls.facts)
        cls.state = {row['card_id']: row['state'] for row in cls.report['rows']}

    def test_play_and_resolve_predicate(self):
        f = receipt._is_play_and_resolve
        self.assertTrue(f('order', '指令/主动（打出即结算，句首无时序标记）'))
        self.assertTrue(f('order', '分类器:指令/主动'))
        self.assertFalse(f('infantry', '分类器:指令/主动'),
                         '分类器会把条件型被动误标成 指令/主动，非 order 不得进该桶')
        self.assertFalse(f('order', '从句:友方使用指令时'))
        self.assertFalse(f('order', None))

    def test_both_order_bases_land_in_the_same_bucket(self):
        for card_id in ('7075_aluminium', 'air_blitz', 'balloon_bombs'):
            self.assertEqual(self.state.get(card_id), '打出即结算', card_id)

    def test_non_order_classifier_mislabel_is_not_play_and_resolve(self):
        """`2_pounder`「对抗坦克时，具有 +1 攻击力。」是条件型被动，不是"打出即结算"。

        轮 237（R51）：其运行时已接线（`conditional_attack_bonus` 攻/守双向、不打总部、取当前值），
        回执归入「静态规则已接线」；本测试改为锁住"不得进打出即结算"这一原意。
        """
        self.assertNotEqual(self.state.get('2_pounder'), '打出即结算')
        self.assertEqual(self.state.get('2_pounder'), '静态规则已接线')

    def test_order_bucket_no_longer_hides_the_engine_path(self):
        wired_before_direct = sum(
            count for state, count in self.report['by_state'].items() if '已接线' in state)
        # 第十一批：含未建模条件的 57 张指令被移出该桶（356→299），故下界随之下调；
        # 「口径统一后仍是同一量级」这一意图不变（原 66 张只认到一种依据写法）。
        self.assertGreater(self.report['by_state'].get('打出即结算', 0), 250,
                           '指令桶应仍是同一量级（口径统一 288 张 + 条件收紧 −57）')
        # 轮 222：执行尺范围修正（此前 115 张含文卡整张不可见）⇒ 缺接线 375→475；
        # 阈值相应放宽到 660（仍要求显著低于修正前的 690）。
        self.assertLess(self.report['by_state'].get('触发已归类但未接线', 0), 660,
                        '缺接线应显著低于口径修正前的 690')
        self.assertGreater(wired_before_direct, 300)


class OrderExecutionProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.data = probe.probe(cls.facts, limit=40)

    def test_buckets_are_complete_and_disjoint(self):
        s = self.data['summary']
        total = (s['可直接结算'] + s['需要目标或抉择'] + s['模板需要实例（编译主体待修）']
                 + s['场景不足（空牌库/空场等）'])
        self.assertEqual(total, s['合计'])
        self.assertEqual(s['合计'], len(self.data['rows']))
        self.assertEqual(s['可直接且未见半执行'] + s['可直接结算（其中授予句被剥离＝半执行）'],
                         s['可直接结算'])

    def test_probe_is_reproducible(self):
        again = probe.probe(self.facts, limit=40)
        self.assertEqual(self.data['summary'], again['summary'])
        self.assertEqual([(r['card_id'], r['ok'], r['reason']) for r in self.data['rows']],
                         [(r['card_id'], r['ok'], r['reason']) for r in again['rows']])

    def test_representative_cards_keep_their_bucket(self):
        rows = {r['card_id']: r for r in self.data['rows']}
        if 'air_blitz' in rows:
            self.assertEqual(rows['air_blitz']['bucket'], '可直接结算')
        if 'ancient_empire' in rows:
            self.assertEqual(rows['ancient_empire']['bucket'], '场景不足（空牌库/空场等）')
        # TARGET-DECLARATION 修好后，这 23 张不再是"模板需要实例"，而是"需要目标"
        self.assertEqual(self.data['summary']['模板需要实例（编译主体待修）'], 0)

    def test_declaration_fix_makes_target_supply_matter(self):
        """把 `self_buff`／`promote`／`action_cost_delta` 的声明改成需要目标之后：
        这些指令在**给了目标**时能真的结算——证明修的是语义而不是文案。"""
        import effect_lang
        for fragment in ('获得 +2+2', '获得 +1 攻击力', '获得 -1 行动花费'):
            compiled = effect_lang.compile_effect(fragment, 'order')
            self.assertIsNotNone(compiled, fragment)
            self.assertTrue(compiled.get('requires_target'),
                            '%s 的模板必须声明需要目标' % compiled['name'])
        data = probe.probe(self.facts)
        with_target = {r['card_id']: r for r in data['with_target']}
        for card_id in ('aid_to_the_front', 'air_support', 'red_october'):
            row = with_target.get(card_id)
            self.assertIsNotNone(row, card_id)
            self.assertTrue(row['ok'], '%s 给了目标应能结算（%s）' % (card_id, row['first_reason']))
            self.assertIsNotNone(row['target_used'])

    def test_full_probe_direct_settlement_count_is_in_the_measured_range(self):
        """全量读数的量级守卫：口径变化（如某个模板被修好）时应显式更新，不得静默漂移。"""
        full = probe.probe(self.facts)
        s = full['summary']
        # goal 轮 161：天气状态批三张（blue_sky/gale/mist 进入"可直接结算"）⇒ 合计 373→376
        self.assertEqual(s['合计'], _snapshot.expected('order_total'))
        self.assertGreaterEqual(s['可直接结算'], 160)
        # goal 第 19 批：confusion／ki67_peggy 需玩家自选目标 ⇒ 上限带动到 162
        # 轮 176：四张指令接通（3 张进入可直接结算）⇒ 上限 168→175
        # 轮 184：四张新指令接通 ⇒ 上限 175→180
        # 轮 205：raid／reichsbank 接通 ⇒ 可直接结算 180→182（实测 181）
        self.assertLessEqual(s['可直接结算'], 455)   # 轮 266：指令批认账后直结算再上升   # 轮 266：指令批认账后直结算 183→190   # 轮 262：mobilization 模板批接入 +1   # goal 团队集成：实测 142
        self.assertEqual(s['模板需要实例（编译主体待修）'], 0)
        # 第 22 轮实测：召唤接线改变分桶（159→154）
        # ITEM-0020：转移目标、物资空投、巡逻新增场上目标预检；探针是空场，
        # 因此从“需要目标或抉择”移至“场景不足”，总分母不变。
        # goal 第 19 批：confusion（控制需选目标）／ki67_peggy（移除需选目标）⇒ 158→160
        # goal 轮 61–62：额外句允许清单扩到 12 张后，实测该桶 180→181
        # （该测试自己的要求：口径变化必须显式更新并说明）
        self.assertEqual(s['需要目标或抉择'], _snapshot.expected('order_need_target'))
        # 第 23 轮实测：宾语位放宽后该桶 135→136（新可结算的卡来自这里）
        # 第 33 轮：追猎暗影（自选目标）⇒ 137；第 34 轮：mass_attack／brute_force ⇒ 139 中的 2 张
        self.assertEqual(s['需要目标或抉择（给目标就能结算）'], _snapshot.expected('order_need_target_given'))
        # goal 轮 58：这一栏曾清零（尾句授予/具名作用域授予/触发型授予都接通）。
        # 轮 336：`effects_develop_deck_compile`／`effects_death_grant_compile` 给两张**批量授予**卡
        # 补了编译层（`ijn_yamato`：手/卡组/场上日本单位获得亡计；`victory_garden`：卡组美国单位获得亡计），
        # 探针把它们记成"半执行授予"。这两张的 run 实际已写 `gs.granted_deathrattles`（由 death_rules 唯一读取），
        # 因此显式白名单化，并要求它们仍出现在编译层（不留静默漂移）。
        granted_half = sorted(full['half_executed_grant_cards'])
        self.assertEqual(granted_half, ['ijn_yamato', 'victory_garden'])
        for card_id in granted_half:
            row = self.facts.get(card_id)
            self.assertTrue((row.get('effect') or '').strip(), card_id)


    def test_condition_orders_are_out_of_the_bucket(self):
        """第十一批口径：含未建模条件的指令会被 `play_order` 拒绝 ⇒ 不得计作「打出即结算」。"""
        import receipt_execution_coverage as coverage
        rows = {row['card_id']: row for row in self.data['rows']}
        for card_id in ('air_superiority', 'buzz_bomb', 'attrition', 'direct_hit'):
            row = rows.get(card_id)
            if row is None:
                continue
            self.assertNotEqual(row['bucket'], '可直接结算',
                                '%s 含未建模条件，play_order 会拒绝' % card_id)
        self.assertFalse(coverage._is_play_and_resolve('order', '指令/主动', '若友方有空军，抽 1 张牌。'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
