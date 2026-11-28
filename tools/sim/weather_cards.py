"""R53 天气牌数据（27 张变体 + 3 张 0 费入口）——来源：所有者 2026-10-20 供图/口述。

结构：3 大方向 × 3 费用档（2k/4k/6k）× 每档 3 个变体 = 27 张可被「预报」生成的天气牌。
预报流程（R53）：选方向 → 每费档**随机展示 1 个变体**（共 3 张）→ 玩家 3 选 1 →
下个友方回合开始时（抽牌后）加入手牌；一方一回合只能**使用**一个天气；可以**预报多次**。

说明（重要）：
  · 卡池（官方快照）目前每个名字只有 **1 张**（`heatwave`/`deluge`/`thunderstorm`/`jungle_fever`/
    `torrential_rain`/`tropical_storm`/`monsoon_rain`/`cyclone`/`scorching_sun`），
    图上每个费用的 3 个变体**不在卡池**里 ⇒ 这些变体以**虚拟卡 id**（`wx_*`）建模，由本模块提供
    名字/费用/正文；它们只在「预报」流程中凭空生成（R57：卡组外），不进牌库/构筑。
  · 运行时接入（下一轮）：`facts.CardFacts.get` 对 `wx_*` 回退到本表；天气效果逐条实现在 weather_effects 层。
"""

ENTRY_CARDS = {
    'blue_sky': {'id': 'blue_sky', 'name': '蓝天', 'name_en': 'BLUE SKY', 'cost': 0,
                 'text': '将是晴天。', 'direction': 'blue_sky'},
    'mist': {'id': 'mist', 'name': '薄雾', 'name_en': 'MIST', 'cost': 0,
             'text': '即将降雨。', 'direction': 'mist'},
    'gale': {'id': 'gale', 'name': '狂风', 'name_en': 'GALE', 'cost': 0,
             'text': '风暴将至。', 'direction': 'gale'},
}

DIRECTIONS = ('blue_sky', 'mist', 'gale')
TIERS = (2, 4, 6)

# direction -> tier -> (中文名, 英文名, [变体正文 a/b/c])
VARIANTS = {
    'blue_sky': {
        2: ('热浪', 'HEATWAVE', [
            '使所有陆军具有 +2 攻击力，空军具有 +3 攻击力，直到回合结束。',
            '使所有友方单位具有 +1 攻击力和 -1 行动花费，直到回合结束。',
            '本回合，友方单位部署时，使其随机对 1 个敌方目标造成等同于其攻击力的伤害。',
        ]),
        4: ('丛林热', 'JUNGLE FEVER', [
            '本回合，使所有单位获得 +3 攻击力。回合结束后，压制未攻击的友方单位。',
            '本回合，友方单位部署或加入时，使其获得 +2 攻击力和闪击。',
            '将 1 个友方单位的复制加入支援阵线。将其压制，直到回合结束。',
        ]),
        6: ('骄阳', 'SCORCHING SUN', [
            '将手中所有单位加入战场。将其压制，直到回合结束。',
            '使所有友方单位获得 +3+2。',
            '本回合，友方空军行动花费为 0，攻击时也对敌方总部造成伤害。',
        ]),
    },
    'mist': {
        2: ('暴雨', 'DELUGE', [
            '增加 6 点防御力，随机分配至所有友方目标。',
            '抑制 1 个单位，抽 1 张牌。',
            '使所有敌方单位获得 -1 攻击力。',
        ]),
        4: ('骤雨', 'TORRENTIAL RAIN', [
            '使所有友方步兵和总部获得 +3 防御力，使其他友方单位获得 +2 防御力。',
            '压制所有敌方单位。',
            '抽 3 张牌，选择并弃 1 张牌。',
        ]),
        6: ('季风雨', 'MONSOON RAIN', [
            '双方移除手中和/或场上 2 张花费最高的卡牌。',
            '使所有单位的攻击力、防御力和行动花费为 2。',
            '使所有友方步兵获得 +2+2 并能再次行动。',
        ]),
    },
    'gale': {
        2: ('雷暴', 'THUNDERSTORM', [
            '造成 3 点伤害，随机分配至所有敌方目标。',
            '随机使 1 张敌方手牌获得 +1 花费，随机使 1 张友方卡牌获得 -1 花费。',
            '随机对 1 个敌方单位造成 5 点伤害。',
        ]),
        4: ('热带风暴', 'TROPICAL STORM', [
            '双方将所有手牌洗入卡组，抽取等同于最大洗入数量的卡牌。',
            '对 1 个敌方目标造成 3 点伤害，随机对敌方单位重复 2 次，每次造成的伤害 -1。',
            '随机使 1 个敌方单位撤退，然后随机消灭 1 个敌方单位。',
        ]),
        6: ('旋风', 'CYCLONE', [
            '抽 3 张牌，对友方总部造成等同于手牌数的伤害。',
            '使所有单位撤退。',
            '对 1 个敌方单位造成 6 点伤害，对相邻目标造成 2 点伤害。',
        ]),
    },
}

_VARIANT_LETTERS = ('a', 'b', 'c')


def variant_id(direction, tier, letter):
    return 'wx_%s_%d%s' % (direction, tier, letter)


def all_weather_cards():
    """27 张变体的完整定义列表：{id, direction, tier, variant, name, name_en, cost, text}。"""
    out = []
    for direction in DIRECTIONS:
        for tier in TIERS:
            name, name_en, texts = VARIANTS[direction][tier]
            for letter, text in zip(_VARIANT_LETTERS, texts):
                out.append({
                    'id': variant_id(direction, tier, letter),
                    'card_id': variant_id(direction, tier, letter),
                    'direction': direction, 'tier': tier, 'variant': letter,
                    'name': name, 'name_en': name_en, 'cost': tier,
                    'type': 'order', 'faction': 'Neutral', 'effect': text,
                })
    return out


_BY_ID = {row['id']: row for row in all_weather_cards()}


def by_id(card_id):
    return _BY_ID.get(card_id)


def variants_for(direction, tier):
    """该方向×该费用的 3 个变体（展示时用 RNG 选 1）。"""
    name, name_en, texts = VARIANTS[direction][tier]
    return [row for row in all_weather_cards()
            if row['direction'] == direction and row['tier'] == tier]


def is_weather_card(card_id):
    return card_id in _BY_ID
