"""轮 254 白名单：workerB 已验证、且本轮已接 producer 的「触发头派发」卡（按牌文精确匹配）。"""
import re

_PAIRS = {
    '392nd_rifles': '其他友方单位部署时，使其获得 +2 攻击力，对其造成 1 点伤害。本单位累计造成的伤害不小于 4 时，升为老兵。',
    '13th_engineers_battalion': '行动花费不小于 3 的友方单位部署时，额外获得 1 个指挥点槽。',
    'hotchkiss_h35': '友方非法国单位部署时，获得 +1 攻击力。',
    'les_terribles': '其他行动花费不小于 3 的友方单位部署时，抽 1 张牌。',
    'rnzaf_kittyhawk': '单位部署时，对敌方总部造成 1 点伤害，使友方总部获得 +1 防御力。',
    'french_75': '每回合，友方部署第一个单位时，使其获得 +1+1。',
    'somua_s35': '每回合，友方部署第一个单位时，使其获得 +1+1 和 -1 行动花费。',
    'envelop': '单位移至前线时，消灭前线所有单位。',
    'missing': '单位移至前线时，将其消灭。',
    '36_kradschtzen': '友方德国单位移至前线时，使其获得 +1 攻击力和 -1 行动花费。',
    'dingo': '本单位攻击敌方总部时，使友方总部获得 +1 防御力，抽 1 张牌。',
    'e13a_jake': '友方失去 1 个指挥点槽时，使所有友方单位获得 +1+1。',
    'e13a_jake': '友方失去 1 个指挥点槽时，使所有友方单位获得 +1+1。',
    'ki21_sally': '被弃掉时，抽 2 张牌。',
    '1005th_rifles': '被敌方指令指向时，抽 1 张牌。',
    '1er_bcp': '敌方抽取“抵抗”时，抽 1 张牌。',
    '27e_dia': '敌方抽取“抵抗”时，对敌方总部造成 2 点伤害。',
    '87_grenadier': '友方反制触发时，获得 +2+2。',
    'blohm_voss_bv_138': '友方反制触发时，抽 1 张牌。',
    'katalina': '触发敌方反制时，获得 +2+2。',
    'vildebeest': '友方单位造成 2 点对战伤害时，对敌方总部造成 2 点伤害。',
    '199th_rifle_regiment': '友方英国或美国单位部署或加入时，本单位获得 +1+1。',
    '186th_folgore': '友方山地单位部署时，使其获得闪击。',
    'dornier_do_18g': '其他友方单位部署时，使其移至前线。',
    'battle_mk_i_pl': '其他友方流亡单位部署时，使其获得 +1+1。',
    'su85': '友方苏联坦克攻击时，使友方总部获得 +3 防御力。',
    'avro_anson': '友方喷火攻击时，抽 1 张牌。',
    'ki51_sonia': '本单位攻击被压制单位时，将其消灭。',
    'beaufighter_tf_mk_x': '其他单位攻击本单位时，先对其造成 3 点伤害。',
    'p40_k': '友方轰炸机被消灭时，随机消灭 1 个敌方单位。',
    '96_infantry_regiment': '其他友方单位部署时，消灭本单位。',
    '12th_guards_mechanised': '攻击力不小于 4 的友方坦克部署时，升为老兵。',
    '269th_rifles': '攻击力不小于 4 的友方坦克部署时，升为老兵。',
    '14_panzergrenadier': '友方部署坦克时，升为老兵。',
    '1st_grenadier_regiment': '消灭对本单位以外的目标造成伤害的敌方单位。',
    '14th_guard_rifles': '在场上的第三回合开始时，升为老兵。',
    '22nd_guards_brigade': '在场上的第三回合开始时，升为老兵。',
    '1st_cavalry_troop': '其他友方单位部署时，本单位获得等同于其行动花费的攻击力。',
    '8e_marocains': '其他友方单位部署时，使友方总部获得等同于其行动花费的防御力。',
    'halifax_b_mk_i': '友方轰炸机部署时，随机对 1 个敌方目标造成等同于其攻击力的伤害。',
    '5th_regiment': '友方失去 1 个指挥点槽时，若在场上，获得 +2+1，若在手中，获得 -2 花费。',
    '33rd_livorno_regiment': '本单位被攻击时，若攻击力大于 1，获得 -1 攻击力。',
    # 轮 298（洗切族：洗切后自身临时行动费；首次洗切使其他友方 +1+1）：
    "3rd_kure_snlf": "友方洗切友方卡组时，具有 -1 行动花费，直到回合结束。",
    "110e_rgiment_motoris": "每回合，友方首次洗切友方卡组时，使其他友方单位获得 +1+1。",
    # 轮 299（洗切群体增益 / 因敌方弃牌抽自身）：
    "m4a1": "无法被敌方指令指向。友方因敌方弃牌时，抽取此牌。",
}


def _norm(text):
    return re.sub(r'\s+', ' ', (text or '').replace('\\r', ' ')).strip()


# 轮 258：牌文从 facts 运行时读取（历史手抄文本在弯引号/空格上有差异，导致 verified 假阴性）。
try:
    from facts import CardFacts as _CardFacts
    _FACTS = _CardFacts()
    VERIFIED_TEXTS = {_norm(_FACTS.get(card_id).get('effect') or ''): card_id
                      for card_id in _PAIRS}
except Exception:                                            # noqa: BLE001
    VERIFIED_TEXTS = {_norm(text): card_id for card_id, text in _PAIRS.items()}


def verified(text):
    return _norm(text) in VERIFIED_TEXTS


def card_id_of(text):
    return VERIFIED_TEXTS.get(_norm(text))
