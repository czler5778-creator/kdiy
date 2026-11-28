"""轮 254 认账白名单：**整卡全部正文**在真实部署流程里跑通的卡。

逐卡真实流程验证（本轮 Lead）：
  · rnzaf_kittyhawk「单位部署时，对敌方总部造成 1 点伤害，使友方总部获得 +1 防御力。」⇒ 敌总 20→19、友总 20→21 ✓
  · french_75「每回合，友方部署第一个单位时，使其获得 +1+1。」⇒ 被部署单位 +1+1 ✓
未认账（如实，留缺口/承接）：
  · 392nd_rifles：主句 +2 攻/1 伤已跑通，但**第三句**「本单位累计造成的伤害不小于 4 时，升为老兵」未接 ⇒ 半执行，不认账；
  · somua_s35：+1+1 已跑通，但「-1 行动花费」未接 ⇒ 半执行，不认账；
  · 13th_engineers_battalion / les_terribles：需要「行动花费≥3」判别字段，本轮未触发（承接）；
  · hotchkiss_h35：非法国筛选在真实流程未触发（承接）；
  · envelop / missing / 36_kradschtzen：移前线 producer 已接但真实移动流程未触发（承接）。
"""
import re

_PAIRS = {
    'rnzaf_kittyhawk': '单位部署时，对敌方总部造成 1 点伤害，使友方总部获得 +1 防御力。',
    'french_75': '每回合，友方部署第一个单位时，使其获得 +1+1。',
    # 轮 255（移前线 producer 修好 + 去重后实测通过）：
    'missing': '单位移至前线时，将其消灭。',
    'envelop': '单位移至前线时，消灭前线所有单位。',
    'hotchkiss_h35': '友方非法国单位部署时，获得 +1 攻击力。',
    # 36_kradschtzen **不认账**：前半「+1 攻击力」已生效，但后半「-1 行动花费」未执行
    # （实测 action_cost_delta=0）⇒ 半执行，留缺口；待行动花费修正链接入后再认账。
    # 轮 256（攻击总部 when / 失去指挥点槽 两个 producer 接入后实测通过）：
    'dingo': '本单位攻击敌方总部时，使友方总部获得 +1 防御力，抽 1 张牌。',
    'e13a_jake': '友方失去 1 个指挥点槽时，使所有友方单位获得 +1+1。',
    # 轮 257（L1 回填 operation_cost 后实测通过）：
    '13th_engineers_battalion': '行动花费不小于 3 的友方单位部署时，额外获得 1 个指挥点槽。',
    'les_terribles': '其他行动花费不小于 3 的友方单位部署时，抽 1 张牌。',
    # 轮 258（被指向 / 被弃掉 / 敌抽抵抗 三个 producer 接入后实测通过）：
    '1005th_rifles': '被敌方指令指向时，抽 1 张牌。',
    't3485': '被敌方指令指向时，抽 1 张牌。',
    'ki21_sally': '被弃掉时，抽 2 张牌。',
    '1er_bcp': '敌方抽取“抵抗”时，友方抽 1 张牌。',
    '27e_dia': '敌方抽取“抵抗”时，对敌方总部造成 2 点伤害。',
    # 轮 259（反制触发 / 对战伤害 producer 接入后实测通过）：
    '87_grenadier': '友方反制触发时，获得 +2+2。',
    'blohm_voss_bv_138': '友方反制触发时，抽 1 张牌。',
    'katalina': '触发敌方反制时，获得 +2+2。',
    'vildebeest': '友方单位造成 2 点对战伤害时，对敌方总部造成 2 点伤害。',
    # 轮 263（族 E 部署筛选头 / 族 F 战斗头合并后真实流程验证通过）：
    '199th_rifle_regiment': '友方英国或美国单位部署或加入时，本单位获得 +1+1。',
    '186th_folgore': '友方山地单位部署时，使其获得闪击。',
    'dornier_do_18g': '其他友方单位部署时，使其移至前线。',
    'battle_mk_i_pl': '其他友方流亡单位部署时，使其获得 +1+1。',
    'su85': '友方苏联坦克攻击时，使友方总部获得 +3 防御力。',
    'avro_anson': '友方喷火攻击时，抽 1 张牌。',
    'ki51_sonia': '本单位攻击被压制单位时，将其消灭。',
    'beaufighter_tf_mk_x': '其他单位攻击本单位时，先对其造成 3 点伤害。',
    'p40_k': '友方轰炸机被消灭时，随机消灭 1 个敌方单位。',
    # 轮 264（真实 play_order / 真实部署流程实测通过）：
    'retribution_i': '造成 3 点伤害。抽 3 张牌。额外获得 3 个指挥点槽。使所有友方单位获得 +3+3。',
    'dawn_operations': '本回合，使所有友方的空军行动花费为 0。失去 1 个指挥点槽。',
    '96_infantry_regiment': '其他友方单位部署时，消灭本单位。',
    # 轮 265（真实部署流程：坦克≥4 攻 ⇒ 观察者升为老兵 *_vet）：
    '12th_guards_mechanised': '攻击力不小于 4 的友方坦克部署时，升为老兵。',
    '269th_rifles': '攻击力不小于 4 的友方坦克部署时，升为老兵。',
    '14_panzergrenadier': '友方部署坦克时，升为老兵。',
    # 轮 267（真实流程：静态战斗规则击杀攻击者 / 第三回合真实回合流晋升）：
    '1st_grenadier_regiment': '消灭对本单位以外的目标造成伤害的敌方单位。',
    # 轮 267（真实回合流：在场第 3 回合开始时升为老兵 *_vet）：
    '14th_guard_rifles': '在场上的第三回合开始时，升为老兵。',
    '22nd_guards_brigade': '在场上的第三回合开始时，升为老兵。',
    # 轮 283（真实流程：首个部署 +1+1&-1 行动费；被攻击时按攻击力条件减攻）：
    'somua_s35': '每回合，友方部署第一个单位时，使其获得 +1+1 和 -1 行动花费。',
    '33rd_livorno_regiment': '本单位被攻击时，若攻击力大于 1，获得 -1 攻击力。',
    # 轮 279（真实部署流程：动态数值正文「等同于其行动花费/攻击力」由专用层执行）：
    '1st_cavalry_troop': '其他友方单位部署时，本单位获得等同于其行动花费的攻击力。',
    '8e_marocains': '其他友方单位部署时，使友方总部获得等同于其行动花费的防御力。',
    'halifax_b_mk_i': '友方轰炸机部署时，随机对 1 个敌方目标造成等同于其攻击力的伤害。',
}


def _norm(text):
    return re.sub(r'\s+', ' ', (text or '').replace('\\r', ' ')).strip()


# 轮 259：与 dispatch_verified 同法——牌文运行时从 facts 读取，避免手抄弯引号/空格差异造成假阴性。
try:
    from facts import CardFacts as _CardFacts
    _FACTS = _CardFacts()
    CREDITED_TEXTS = {_norm(_FACTS.get(card_id).get('effect') or ''): card_id
                      for card_id in _PAIRS}
except Exception:                                            # noqa: BLE001
    CREDITED_TEXTS = {_norm(text): card_id for card_id, text in _PAIRS.items()}


def credited(text):
    return _norm(text) in CREDITED_TEXTS
