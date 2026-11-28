"""生成/检索层：**带限定**的生成、定向抽牌与官方"开发"。

为什么需要它：未命中牌文里"生成/检索"是一整类句式，而 `effect_lang` 已有的三个具名模板
（`add_named_to_hand`／`add_named_to_support`／`draw_named`）只处理**引号卡名**；真实牌文
还大量出现**按阵营/兵种/花费限定**的写法（下列牌文全部取自卡池原文，不手抄）：

  · 亡计：随机将 1 张苏联步兵加入手牌。（步兵第 13 团）
  · 亡计：随机将 1 张花费不大于 1 的日本单位加入手牌。（Ki-27 九七战）
  · 友方回合结束时，随机将 1 个花费为 1 的美国步兵加入支援阵线。（C-47 空中列车）
  · 部署：抽 1 张空军。（USAAF 喷火 IX）
  · 部署：抽 2 张花费为 1 的单位。（Ki-46 百式司侦）
  · 部署：从“两栖进攻”、“扩张”和“为了繁荣”中开发 1 张。（步兵第百五十一联队）

本层只通过 `effect_registry.pattern` 注册，不与其它层模块互相 import（抽牌主体守卫在
运行时复用 `effect_lang` 那一份，见 `_subject_is_other`），因此新增一层＝新增一个
`effects_*.py`。

## 判定与边界（宁可拒绝也不近似）

1. **卡池来自真实卡池数据**：只读 `facts` 的 faction／type／cost／collectible 字段，
   不硬编码任何卡号清单。池口径与 `tools/mvp/derive.py` 的"可确定筛选"一致——只取
   `collectible` 卡（`collectible=false` 多为衍生/晋升形态）。**未核实**官方"随机生成"
   是否排除这类卡，因此每次执行都把 `pool_size` 与 `assumption` 一并返回。
2. **随机一律走注入的 `actions.rng`**：未注入时取池中第一张（卡号字典序）并在返回值里
   如实标注 `rng='not_injected（未注入 rng，取池中第一张）'`；不使用全局 random，
   同一 seed 可复现。
3. **手牌上限 9**（`facts.HAND_LIMIT`）：满了就不再加入并如实报 `not_added`
   （与 `add_named_to_hand` 同口径，不凭空改成弃牌）。
4. **只编译"整句到此结束"的写法**：命中片段之后只允许句号／分号／空白（`_TAIL`）。
   于是"抽 2 张单位。回合结束时弃掉。"（动员）与"随机将 1 个…加入支援阵线，
   使其获得此效果。"（剑兵团）这类**后面还有未建模子句**的牌文一律不命中，不做半编译。
5. **说不清的限定词一律拒绝**：`精英`（卡池没有该字段）、`海军`／`特种`／`中型或重型`
   ／`主国`／`流亡`／`研发`／`构筑之外的`（需要派生子类别与运行时规则）、兵种并列、
   两个阵营、`敌方手牌`／`复制`（需要隐藏信息与复制语义）。
6. **"开发"按已归档来源实现**：`data/mechanics/用户游戏词条规则-2026-10-04.md` 能力类 15
   ——"从特定卡池中的随机 3 张牌中选择 1 张，并将其加入手牌"。因此 `develop_named`
   必须由调用方显式给出 `choice`（并可用 `options` 把候选原样传回，见该模板 docstring）。
   **按类别开发**（"开发 1 张德国反制"）不在这里实现：候选池要用到派生子类别
   （海军／特种／轻中重型坦克／主国）与数值门槛，那些规则在 `tools/mvp/derive.py`，
   在 tools/sim 里重写一份就是两处口径漂移——整类拒绝，等派生层接入。

## 本层在择优顺序里的位置

本层用 `declare_priority()` 显式声明 4 个模板的顺序，且顺序＝本文件的定义顺序（也是
注册顺序）。这样 `effect_order()` 与"注册顺序"在层内一致，`test_sim_effect_split.py`
的"旧规则 vs 注册表规则逐卡等价"对**同时命中本层多条模板**的牌文仍然成立。
4 条形状互不相交（手牌生成／阵线生成／定向抽牌／具名开发），所以声明顺序只是把
"没有历史模板命中时按定义顺序取第一条"写成显式契约。语义不变性另由本层测试的
`test_new_templates_rank_after_every_historical_template` 守卫（层声明不得插到历史头之前）。
"""
import re

import named_target
from effect_registry import declare_priority, pattern
from facts import HAND, HAND_LIMIT, SUPPORT

# ── 限定词词表（闭集：表外的写法一律拒绝）──────────────────────
UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
FACTION_WORDS = {'英国': 'Britain', '德国': 'Germany', '苏联': 'Soviet', '日本': 'Japan',
                 '美国': 'USA', '法国': 'France', '意大利': 'Italy', '波兰': 'Poland',
                 '芬兰': 'Finland', '澳新军团': 'Anzac', '中立': 'Neutral'}
TYPE_WORDS = {'单位': UNIT_TYPES, '步兵': ('infantry',), '坦克': ('tank',),
              '炮兵': ('artillery',), '战斗机': ('fighter',), '轰炸机': ('bomber',),
              '空军': ('fighter', 'bomber'), '陆军': ('infantry', 'tank', 'artillery'),
              '指令': ('order',), '反制': ('countermeasure',)}

# 命中片段之后只允许句号／分号／空白：整句到此结束才算可编译（第 4 条边界）
_TAIL = r'(?:[。；\s])*$'

# 生成：随机将 N 张<限定>加入手牌/手中/支援阵线
# 反例（都不命中，见测试）：'分别随机将 1 个花费不大于 3 的美国单位加入支援阵线和手牌。'
#                        '亡计：若是敌方回合，随机将 1 个日本陆军加入支援阵线，使其获得此效果。'
_GENERATE_RE = re.compile(
    r'随机将 *(?P<count>\d+) *(?:张|个) *(?P<filter>[^，。；、]{1,16}?)'
    r'加入(?P<dest>手牌|手中|支援阵线)' + _TAIL)

# 定向抽牌：抽 N 张<限定>（"抽 N 张牌" 由历史模板 draw 负责，本模板的限定词不许解析成'牌'）
# 反例（都不命中）：'抽 1 张牌。' '抽 2 张单位。回合结束时弃掉。' '抽 1 张单位，将 1 张复制加入手牌。'
_DRAW_RE = re.compile(r'抽 *(?P<count>\d+) *张 *(?P<filter>[^，。；、]{1,16}?)' + _TAIL)

# 开发（具名池）：从“A”、“B”和“C”中开发 1 张
# 反例（都不命中）：'开发 1 张德国反制。' '开发 2 张“惩戒”。' '从“爆破”、“计划”和“生产”中开发 1 张，开发 1 张英国海军牌。'
_DEVELOP_NAMED_RE = re.compile(
    r'从(?P<names>(?:[“"][^”"]+[”"](?:、|和)?)+)中开发 *(?P<count>\d+) *张' + _TAIL)
_QUOTED_NAME_RE = re.compile(r'[“"]([^”"]+)[”"]')

# 未说明项（写进每次执行的返回值，不当作已核实）
POOL_ASSUMPTION = ('池＝卡池中满足该限定且 collectible 的卡（与 tools/mvp/derive.py 的'
                   '可确定筛选同口径）；是否应含 collectible=false 的衍生/晋升形态未核实')
NAME_AMBIGUITY_NOTE = named_target.NOTE
DEVELOP_ASSUMPTION = ('开发＝从特定卡池随机 3 张中选 1 张加入手牌'
                      '（data/mechanics/用户游戏词条规则-2026-10-04.md 能力类 15）；'
                      '池不足 3 张时全部展示、池顺序按 rng 抽取（未核实官方在池<3 时的行为）')


def _parse_filter(raw):
    """把"花费不大于 1 的日本单位"解析成 {'faction','types','cost_le','cost_eq'}；说不清返回 None。

    拒绝优先：引号卡名、未登记阵营/兵种、表外词（精英/海军/特种/主国/流亡/研发…）、
    多个阵营或兵种并列、`非X` 否定式，一律返回 None —— 由调用方保持整条模板不命中。
    """
    text = (raw or '').strip()
    if not text or re.search(r'[“”"‘’]', text):
        return None
    spec = {'faction': None, 'types': None, 'cost_le': None, 'cost_eq': None}
    match = re.match(r'花费不大于 *(\d+) *的', text)
    if match:
        spec['cost_le'] = int(match.group(1))
        text = text[match.end():]
    else:
        match = re.match(r'花费为 *(\d+) *的', text)
        if match:
            spec['cost_eq'] = int(match.group(1))
            text = text[match.end():]
    for word in sorted(FACTION_WORDS, key=len, reverse=True):
        if text.startswith(word):
            spec['faction'] = FACTION_WORDS[word]
            text = text[len(word):]
            break
    for word in sorted(TYPE_WORDS, key=len, reverse=True):
        if text.startswith(word):
            spec['types'] = TYPE_WORDS[word]
            text = text[len(word):]
            break
    if text == '牌':            # "苏联牌"：该阵营不限兵种
        text = ''
    if text or (spec['faction'] is None and spec['types'] is None):
        return None
    return spec


def _pool(actions_, spec):
    """从**真实卡池**里筛出候选人（卡号字典序，保证未注入 rng 时也可复现）。"""
    facts = actions_.gs.facts
    out = []
    for card_id, raw in facts.catalog.cards.items():
        if not raw.get('collectible'):
            continue
        card = facts.get(card_id)
        if spec['faction'] and card['faction'] != spec['faction']:
            continue
        if spec['types'] and card['type'] not in spec['types']:
            continue
        cost = card['cost']
        if spec['cost_le'] is not None and not (type(cost) is int and cost <= spec['cost_le']):
            continue
        if spec['cost_eq'] is not None and cost != spec['cost_eq']:
            continue
        out.append(card_id)
    return sorted(out)


def _card_matches(facts, card_id, spec):
    card = facts.get(card_id)
    if spec['faction'] and card['faction'] != spec['faction']:
        return False
    if spec['types'] and card['type'] not in spec['types']:
        return False
    cost = card['cost']
    if spec['cost_le'] is not None and not (type(cost) is int and cost <= spec['cost_le']):
        return False
    if spec['cost_eq'] is not None and cost != spec['cost_eq']:
        return False
    return True


def _subject_is_other(text, index):
    """这个"抽 N 张…"的主体是不是**别人**——复用 effect_lang 的抽牌主体守卫（单一实现）。"""
    from effect_lang import _draw_subject_is_other
    return _draw_subject_is_other(text, index)


def _rng_note(rng):
    return 'injected' if rng is not None else 'not_injected（未注入 rng，取池中第一张）'


def _compile_generate(text, destination):
    """生成模板的公共编译：`destination` 为 'hand' 或 'support'。"""
    match = _GENERATE_RE.search(text or '')
    if not match:
        return None
    found = match.group('dest')
    if destination == 'hand' and found not in ('手牌', '手中'):
        return None
    if destination == 'support' and found != '支援阵线':
        return None
    spec = _parse_filter(match.group('filter'))
    if spec is None:
        return None
    count = int(match.group('count'))
    raw = match.group('filter')
    name = 'random_add_to_hand' if destination == 'hand' else 'random_add_to_support'

    def run(actions_, side_, target=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法判定卡池'}
        pool = _pool(actions_, spec)
        base = {'filter': raw, 'pool_size': len(pool),
                'rng': _rng_note(getattr(actions_, 'rng', None)), 'assumption': POOL_ASSUMPTION}
        if not pool:
            return dict(base, ok=False, reason='卡池里没有满足“%s”的卡' % raw)
        rng = getattr(actions_, 'rng', None)
        player = actions_.gs.players[side_]
        made = []
        for _ in range(count):
            if destination == 'hand' and len(player.hand) >= HAND_LIMIT.value:
                break
            if destination == 'support' and player.free_slots(SUPPORT) <= 0:
                break  # PLAYER-043：普通加入满支援阵线时不加入，不取消整个效果
            picked = rng.choose(pool) if rng is not None else pool[0]
            if destination == 'hand':
                inst = actions_.gs.new_instance(picked, side_, HAND)
                player.hand.append(inst)
                made.append(inst.inst)
            else:
                inst = actions_.gs.new_instance(picked, side_, SUPPORT)
                slot = player.place(inst, SUPPORT)
                if slot is None:
                    raise AssertionError('预检后支援阵线空位消失')
                made.append(inst.inst)
        if destination == 'hand':
            return dict(base, ok=True, added=made, not_added=count - len(made))
        return dict(base, ok=True, placed=made, not_added=count - len(made))

    result = {'name': name, 'count': count, 'filter': raw, 'destination': destination,
              'run': run, 'requires_target': False, 'assumption': POOL_ASSUMPTION}
    return result


@pattern('random_add_to_hand')
def _random_add_to_hand(actions, side, text, card_id):
    """随机将 N 张<限定>加入手牌（限定＝阵营／兵种／花费，池取自真实卡池）。"""
    return _compile_generate(text, 'hand')


@pattern('random_add_to_support')
def _random_add_to_support(actions, side, text, card_id):
    """随机将 N 张/个<限定>加入支援阵线（阵线满时如实报部分结果）。"""
    return _compile_generate(text, 'support')


@pattern('draw_filtered')
def _draw_filtered(actions, side, text, card_id):
    """抽 N 张<限定>：从**本方牌库**按牌库顺序检索符合限定的牌加入手牌。

    未说明项（进回执，不当作已核实）：取牌后是否洗切、牌库中同多张时的顺序。
    本实现按牌库顺序取前 N 张且不洗切，与历史模板 `draw_named` 同口径。
    """
    match = _DRAW_RE.search(text or '')
    if not match:
        return None
    if _subject_is_other(text, match.start()):
        return None
    spec = _parse_filter(match.group('filter'))
    if spec is None:
        return None
    count = int(match.group('count'))
    raw = match.group('filter')
    assumption = '按牌库顺序取前 N 张、取牌后不洗切（与 draw_named 同口径，未核实）'

    def run(actions_, side_, target=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法检索牌库'}
        facts = actions_.gs.facts
        player = actions_.gs.players[side_]
        base = {'filter': raw, 'assumption': assumption}
        moved = []
        # 第三十九批（IND-0091-003）：**整句预检**——不够就一张都不移动
        candidates = [inst for inst in player.deck
                      if _card_matches(facts, inst.card_id, spec)]
        if len(candidates) < count:
            return dict(base, ok=False, drawn=[],
                        reason='牌库里没有满足“%s”的牌（需要 %d 张，实际 %d 张）'
                               % (raw, count, len(candidates)))
        if len(player.hand) + count > HAND_LIMIT.value:
            return dict(base, ok=False, drawn=[], reason='手牌已满',
                        detail='余 %d 位，需要 %d 张'
                               % (HAND_LIMIT.value - len(player.hand), count))
        for _ in range(count):
            found = next((inst for inst in player.deck
                          if _card_matches(facts, inst.card_id, spec)), None)
            if found is None:
                return dict(base, ok=False, drawn=moved,
                            reason='牌库里没有满足“%s”的牌' % raw)
            if len(player.hand) >= HAND_LIMIT.value:
                return dict(base, ok=False, drawn=moved, reason='手牌已满')
            player.deck.remove(found)
            player.hand.append(found)
            found.move_to(HAND)
            moved.append(found.inst)
            actions_.gs.log.append(('draw_filtered', side_, found.inst, found.card_id))
        from event_hooks import notify_draw
        notify_draw(actions_, side_, len(moved), cards=moved)
        return dict(base, ok=True, drawn=moved)

    return {'name': 'draw_filtered', 'count': count, 'filter': raw, 'run': run,
            'requires_target': False, 'assumption': assumption}


@pattern('develop_named')
def _develop_named(actions, side, text, card_id):
    """开发（具名池）：从“A”、“B”和“C”中开发 1 张。

    依据 `data/mechanics/用户游戏词条规则-2026-10-04.md` 能力类 15：开发＝**从特定卡池
    随机 3 张中选择 1 张**并加入手牌。因此本模板 `requires_choice=True`，`run` 必须拿到
    显式 `choice`；候选可经 `options` 原样传回，避免同一效果两次调用消耗两次 rng。

    拒绝的形状（返回 None）：`开发 N 张`（N≠1：多次开发的次序与去重未说明）、单个具名
    （"开发 1 张“惩戒”" 没有"从…中"池），以及**按类别开发**（池需要 tools/mvp/derive.py
    的子类别与运行时规则，见模块 docstring 第 6 条）。
    """
    match = _DEVELOP_NAMED_RE.search(text or '')
    if not match:
        return None
    count = int(match.group('count'))
    if count != 1:
        return None
    names = [name.strip() for name in _QUOTED_NAME_RE.findall(match.group('names'))]
    if len(names) < 2:
        return None

    def run(actions_, side_, target=None, *, choice=None, options=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法判定开发池'}
        facts = actions_.gs.facts
        pool = []
        missing = []
        for name in names:
            target_ = named_target.resolve(facts, name)
            if not target_.ok:
                missing.append(name)
                continue
            pool.append(target_.card_id)
        base = {'pool_names': list(names), 'pool_size': len(pool),
                'assumption': DEVELOP_ASSUMPTION + '；' + NAME_AMBIGUITY_NOTE}
        if missing:
            return dict(base, ok=False, reason='卡池里没有“%s”' % '、'.join(missing))
        if options is None:
            rng = getattr(actions_, 'rng', None)
            options = (rng.pick(pool, min(3, len(pool))) if rng is not None
                       else sorted(pool)[:3])
        else:
            options = list(options)
        if type(choice) is not int or not 0 <= choice < len(options):
            return dict(base, ok=False, options=options,
                        reason='必须显式选择开发候选 0~%d' % (len(options) - 1))
        picked = options[choice]
        player = actions_.gs.players[side_]
        if len(player.hand) >= HAND_LIMIT.value:
            return dict(base, ok=False, options=options, developed=picked, reason='手牌已满')
        inst = actions_.gs.new_instance(picked, side_, HAND)
        player.hand.append(inst)
        actions_.gs.log.append(('develop_named', side_, inst.inst, picked))
        return dict(base, ok=True, options=options, developed=picked, hand=inst.inst)

    return {'name': 'develop_named', 'count': 1, 'pool_names': names, 'run': run,
            'requires_target': False, 'requires_choice': True,
            'assumption': DEVELOP_ASSUMPTION + '；' + NAME_AMBIGUITY_NOTE}


# 本层在全局择优顺序里的位置：顺序＝定义顺序（层内注册顺序），见模块 docstring
declare_priority(('random_add_to_hand', 'random_add_to_support', 'draw_filtered',
                  'develop_named'))
