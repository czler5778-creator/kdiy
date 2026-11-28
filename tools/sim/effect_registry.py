"""效果模板注册表：让**新增模板不再需要改同一个文件**。

为什么需要（ITEM-0091 提速项）：拆分前 60 个模板全在 tools/sim/effect_lang.py 一个
97KB 文件里，任何并行工作都要改同一个文件——这是唯一无法回避的写冲突点。
本模块把"模板集合"与"模板实现"分开：

  · `pattern(name)`：任意 `effects_*.py` 模块用它注册模板（与原来同名同形，可平移）；
  · `build(name, ...)`：模板之间按**名字**互相调用，避免模块互相 import 造成环；
  · `discover()`：按文件名排序自动 import 所有 `effects_*.py`，因此**没有**一份
    需要共同编辑的"模块清单"；
  · `effect_order()`：编译时的择优顺序。历史顺序（`set_priority_head`，由 effect_lang
    传入）在前，各层模块用 `declare_priority()` 补充的顺序居中，其余按注册顺序殿后——
    保证拆分前后**选中的模板逐卡不变**（由 tools/sim/effect_snapshot.py 守卫）。

模块可以是**层**（如 effects_targeting.py），也可以是**批**：只要文件名以 effects_ 开头
就会被发现，无需登记。
"""
import importlib
import pathlib
import pkgutil

PATTERNS = []                 # [(name, builder)]，注册顺序
BY_NAME = {}                  # {name: builder}
_PRIORITY_HEAD = ()           # effect_lang 传入的历史顺序
_PRIORITY_EXTRA = []
_PRIORITY_HEAD_DECLARED = []          # 各模块声明的顺序
_DISCOVERED = []
EMPTY_MODULES = []            # 被 import 但一个模板都没登记的模块（发现规则误抓的告警）
# 名字以 effects_ 开头但**不是**层模块的既有文件：卡池触发器分类（effects_catalog）
# 与注册表自己。新增这类文件时才需要在这里补一行。
NOT_LAYER_MODULES = ('effect_lang', 'effects_catalog', 'effects_registry')


def pattern(name):
    """把一个模板构造器登记进注册表（drop-in 替代 effect_lang 里的同名装饰器）。"""
    def wrap(fn):
        if name in BY_NAME:
            # 轮 271：**幂等**——同一实现文件被两次 import（例如 effect_lang 以不同模块名执行两次）时
            # 不应崩溃；只有"不同实现争同一名字"才是真冲突。
            _existing = BY_NAME[name]
            if getattr(_existing, '__code__', None) is not None and \
                    getattr(fn, '__code__', None) is not None and \
                    _existing.__code__.co_filename == fn.__code__.co_filename:
                return _existing
            raise ValueError('模板名重复：%s' % name)
        PATTERNS.append((name, fn))
        BY_NAME[name] = fn
        return fn
    return wrap


def build(name, actions, side, text, card_id=None):
    """按名字调用另一个模板构造器；名字不存在返回 None（调用方须处理）。"""
    fn = BY_NAME.get(name)
    if fn is None:
        return None
    return fn(actions, side, text, card_id)


def set_priority_head(names):
    global _PRIORITY_HEAD
    _PRIORITY_HEAD = tuple(names)


def declare_priority(names):
    """层模块声明自己新增模板的相对顺序（不必改 effect_lang）。"""
    for name in names:
        if name not in _PRIORITY_EXTRA:
            _PRIORITY_EXTRA.append(name)


_COMBINED_CLAIMED = set()


def declare_combined(names):
    """层声明"这些模板**吃下整句**"（锚定整句的组合子句模板）。

    语义（`effect_lang._matches` 消费）：某条已被声明的模板命中该文本时，**该文本的其它命中全部丢弃**
    ——整句已被完整解释，其它命中都是它的子句（历史头模板排在前面 ⇒ 不丢就会出现"只结算半句"）。
    重复调用幂等；未注册的名字忽略。
    """
    for name in names:
        _COMBINED_CLAIMED.add(name)


def combined_claimed():
    """当前被声明为"整句形态"的模板名集合（供编译器消费）。"""
    return frozenset(_COMBINED_CLAIMED)


def declare_priority_head(names):
    """层模块声明自己的模板要排在**其它层的前面**（历史头之后、其余层声明之前）。

    为什么需要：某些层是**上位形态**，必须压过更笼统的层。例子（第二十三批实测）：
    `effects_hand` 的通道模板 `select_from_hand` 命中「部署：选择 1 张手牌。」即赢，
    而"选择 + 后果"的后果模板和它在同一张牌上竞争，`declare_priority` 只能排在后面，
    于是永远赢不了——那 24 张"只有通道、没有后果"的牌就无法真正执行。

    只影响 `_PRIORITY_EXTRA`（各层声明的相对顺序），**不动**历史头 `_PRIORITY_HEAD`：
    历史模板的择优顺序必须保持原样（由 test_sim_effect_split 的等价证明守住）。
    重复调用幂等；未注册的名字会被忽略（注册表只认识已 `@pattern` 注册的模板）。
    """
    for name in reversed(list(names)):
        if name in _PRIORITY_EXTRA:
            _PRIORITY_EXTRA.remove(name)
        _PRIORITY_EXTRA.insert(0, name)
        if name not in _PRIORITY_HEAD_DECLARED:
            _PRIORITY_HEAD_DECLARED.append(name)


def effect_order():
    """编译择优顺序：历史头 → 各层声明 → 其余按注册顺序。"""
    ordered = list(_PRIORITY_HEAD)
    seen = set(ordered)
    for name in _PRIORITY_EXTRA:
        if name not in seen:
            ordered.append(name)
            seen.add(name)
    for name, _ in PATTERNS:
        if name not in seen:
            ordered.append(name)
            seen.add(name)
    return tuple(ordered)


def discover(exclude=NOT_LAYER_MODULES):
    """按文件名排序 import 同目录下所有 `effects_*.py`（幂等）。

    被 import 但**没有登记任何模板**的模块记进 `EMPTY_MODULES`：这说明发现规则抓到了
    非层模块（历史上 effects_catalog.py 就是这种），必须显式处理而不是默默吞掉。
    """
    here = pathlib.Path(__file__).resolve().parent
    imported = []
    for info in sorted(pkgutil.iter_modules([str(here)]), key=lambda item: item.name):
        if not info.name.startswith('effects_') or info.name in exclude:
            continue
        if info.name in _DISCOVERED:
            continue
        before = len(PATTERNS)
        importlib.import_module(info.name)
        _DISCOVERED.append(info.name)
        imported.append(info.name)
        if len(PATTERNS) == before and info.name not in EMPTY_MODULES:
            EMPTY_MODULES.append(info.name)
    return imported


def state():
    """给回执用的注册表读数。"""
    return {'templates': len(PATTERNS),
            'names': [name for name, _ in PATTERNS],
            'order': list(effect_order()),
            'discovered_modules': list(_DISCOVERED),
            'modules_without_templates': list(EMPTY_MODULES),
            'not_layer_modules': list(NOT_LAYER_MODULES),
            'priority_head': list(_PRIORITY_HEAD),
            'priority_extra': list(_PRIORITY_EXTRA),
            'priority_head_declared': list(_PRIORITY_HEAD_DECLARED)}
