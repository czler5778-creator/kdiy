"""轮 253 Lead 认账白名单：**逐卡运行验证通过**的「静态光环/限制」卡（模板早已存在并生效，只是回执没认账）。

验证记录（Lead 亲自在真实引擎里跑，见 scratch/probe_r253_workerA2.py）：
  · panzer_iiie：其他友方闪击坦克 +2 攻击（bt7 2→4，非闪击步兵不变）
  · 392nd_rifles_vet：所有友方受伤单位 +2 攻击（受伤步兵 1→3）
  · type_4_chito：友方冲击单位 +2 攻击（冲击步兵 1→3）
  · 112th_infantry_regiment：每有 1 个相邻单位 +2 攻击（1 相邻 → 3）
  · 220th_rifles：每有 1 个受伤单位 +2 攻击（1 个受伤 → 4）
  · tiger_ih：无法被压制（`has_restriction` 判据 True）
  · 10th_guards_regiment：无法撤退或被抑制（`has_restriction` 判据 True）
未通过（本轮不认账、留缺口）：909th_roslavl／yak_9_pl（静态关键词授予的读取路径待核）、
122nd_korsun／a20b（费用缩放的实际扣费路径待核）、252nd_rifles_vet（复合：限制+对战减伤，需另验）。
"""
import re

# 5 张光环类（→ 光环已接线）
STATIC_AURA_TEXTS = {
    # 轮 278（多效果条件静态：数值+词条；正/反例见 test_sim_batch_278）：
    '若未受伤，具有 +2 攻击力和奋战。': 'kyushu_j7w3',
    '若友方单位数不小于 3，具有闪击和守护。': 't3485_1944',
    '若友方没有手牌，具有伏击、闪击和奋战。': 'yamagata_regiment',
    # 轮 277（条件静态：clause_chain.predicate 每帧求值；真实读数正/反例见 test_sim_batch_277）：
    '若友方先手，具有 +1 花费。': '185th_folgore',
    '若有行动花费不小于 3 的友方单位，具有 -3 花费。': 'b24d',
    '若友方手牌数小于敌方，具有 +2 攻击力。': 'sakura_regiment',
    '若上回合友方部署过英国步兵，具有 +2 攻击力，直到回合结束。': 'defiant_mk_i',
    '若有友方坦克，具有 +1 攻击力。': 'wespe',
    # 轮 272（计数型光环动态求值：每有 1 个友方守护单位 ⇒ 其他友方 +1 攻）：
    '每有 1 个友方守护单位，其他友方单位具有 +1 攻击力。': 'sdf',
    # 轮 271（R56 唯一友方：无并列时 +4 攻，有第二友方时归零，真实读数）：
    '若本单位是唯一友方单位，具有 +4 攻击力。': '171_infantry_regiment',
    # 轮 270（动态求值桥：auras 每帧重算；真实引擎读数见 test_sim_batch_270）：
    '本单位在前线时，具有 +2 攻击力。部署：与 1 个友方单位交换位置。': '39_panzergrenadier',
    '在前线时，具有 +1 攻击力。': 'brewster_f2a',
    '其他友方守护单位具有 +2 攻击力和闪击。': 'royal_west_kents',
    '其他友方单位具有 +1 攻击力，友方回合结束时，将其完全修复。': '5th_medical_battalion',
    '所有攻击力不小于 4 的友方陆军具有闪击。': 'panzer_ivh_vet',
    # 轮 268（真实引擎实测：面板光环按当前场面计数，attack 高出于基线）：
    '前线每有 1 个友方单位，具有 +1 攻击力。': '3inch_m5',
    '每有 1 个相邻日本单位，具有 +1 攻击力。': '3rd_yokosuka',
    '敌方每比友方多 1 个指挥点槽，具有 +1 攻击力。': '78th_yongsan',
    '每有 1 个其他友方“D3A 九九舰爆”，具有 +2 攻击力。': 'aichi_d3a2',
    # 轮 268（真实引擎实测：面板光环按当前场面计数，attack 高出于基线）：
    '其他友方闪击坦克具有 +2 攻击力。': 'panzer_iiie',
    '所有友方受伤单位具有 +2 攻击力。': '392nd_rifles_vet',
    '友方冲击单位具有 +2 攻击力。': 'type_4_chito',
    '每有 1 个相邻单位，具有 +2 攻击力。': '112th_infantry_regiment',
    '每有 1 个受伤单位，具有 +2 攻击力。': '220th_rifles',
    # 轮 259（static_spec → auras 桥后实测）：
    '每有 1 个友方单位，具有 -1 花费。': '122nd_korsun',
    '每有 1 个友方美国单位，具有 -1 花费。': 'a20b',
    '友方步兵具有闪击。': '909th_roslavl',
}

# 2 张限制类（→ 静态规则已接线）
STATIC_RESTRICTION_TEXTS = {
    # 轮 267：静态战斗规则（实测：敌方单位攻击本单位以外的目标后，该攻击者被消灭）。
    '1st_grenadier_regiment': '消灭对本单位以外的目标造成伤害的敌方单位。',
    '无法被压制。': 'tiger_ih',
    '无法撤退或被抑制。': '10th_guards_regiment',
}


def _norm(text):
    return re.sub(r'\s+', ' ', (text or '').replace('\r', ' ')).strip()


def aura_verified(text):
    return _norm(text) in STATIC_AURA_TEXTS


def restriction_verified(text):
    return _norm(text) in STATIC_RESTRICTION_TEXTS
