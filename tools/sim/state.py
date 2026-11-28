"""L1 状态层：双方资源、手牌/卡组/弃牌、支援阵线与前线槽位、回合信息。

槽位是有序列表（含 None 空位），因为"相邻"与"战线"都依赖位置——`别4 OTK` 的循环判断
需要知道"第 2 张在支援阵线的哪一格"。容量与手牌上限来自官方文档（见 facts.SOURCE_LANE_CAPACITY）。
"""
from facts import (DECK, DISCARD, FRONTLINE, HAND, Instance, LANE_CAPACITY, ON_BOARD,
                   SOURCE_LANE_CAPACITY, SUPPORT)
from sources import OFFICIAL, Sourced, Undecidable

# 官方数值
HQ_DEFENSE = Sourced(20, OFFICIAL, '官方规则手册：双方 HQ 初始 20 点防御')
SLOT_MAX = Sourced(12, OFFICIAL, '官方规则手册：指挥点槽每回合 +1，最高 12')
SLOT_HARD_CAP = Sourced(24, OFFICIAL, '官方：卡牌可突破，槽位上限 24')
CP_PER_TURN_CAP = Sourced(12, OFFICIAL, '官方规则手册：一回合指挥点＝当前槽数，上限 12')


class Player:
    def __init__(self, side, hq_defense=20):
        self.side = side                  # 'self' / 'opp'
        self.slots = 0                    # 指挥点槽
        self.command_points = 0           # 本回合剩余指挥点
        self.hq = hq_defense
        self.support = [None] * LANE_CAPACITY[SUPPORT]
        self.frontline = [None] * LANE_CAPACITY[FRONTLINE]
        self.hand = []
        self.deck = []
        self.discard = []
        self.occupied_frontline = False   # 谁占前线（同一时间只有一方）
        self.immunity_until = None        # 总部临时免疫到期
        self.protect_flags = set()        # 总部级状态（如 {'免疫'}）；语义见 effect_lang 第六批

    def lane(self, zone):
        if zone == SUPPORT:
            return self.support
        if zone == FRONTLINE:
            return self.frontline
        raise ValueError('不是场上的区：%s' % zone)

    def occupies_frontline(self):
        """**本方**是否已占领前线（同一时间只有一方占线）。

        与 `frontline` 有没有格子**不是**同一件事：预置初态（`build_state`）和测试夹具
        直接写 `place(...)` 不经过 `claim_frontline`，所以这里按**实际占格**判定，
        同时把发现的占线补记到 `occupied_frontline`。
        """
        if any(unit is not None for unit in self.frontline):
            self.occupied_frontline = True
        return bool(self.occupied_frontline)

    def units_on_board(self, facts=None, card_id=None):
        out = []
        for zone in (SUPPORT, FRONTLINE):
            for inst in self.lane(zone):
                if inst is None:
                    continue
                if card_id is None or inst.card_id == card_id:
                    out.append(inst)
        return out

    def free_slots(self, zone):
        return sum(1 for cell in self.lane(zone) if cell is None)

    def place(self, inst, zone, index=None):
        """**不预检**的底层落位原语：只认格位是否为空，**不**检查前线独占。

        调用层（`Movement.can_move_to`、`spawn_ops.spawn_unit`、
        `effects_named_battlefield`、`actions.deploy`）负责先用
        `preferred_slots`／`claim_frontline` 做独占预检；测试夹具可直接用它
        构造"双方同在前线"这类**故意非法**的初态。
        """
        lane = self.lane(zone)
        if index is None:
            if not any(cell is None for cell in lane):
                return None
            index = lane.index(None)
        if lane[index] is not None:
            return None
        lane[index] = inst
        inst.move_to(zone)
        return index

    def remove_from_board(self, inst):
        for zone in (SUPPORT, FRONTLINE):
            lane = self.lane(zone)
            if inst in lane:
                lane[lane.index(inst)] = None
                return zone
        return None


class GameState:
    """最小对局状态：双方、回合方、行动序号、事件日志。"""

    def __init__(self, facts, hq_defense=20):
        self.facts = facts
        self.players = {'self': Player('self', hq_defense), 'opp': Player('opp', hq_defense)}
        self.turn = 1
        self.active = 'self'
        self.action_index = 0             # 回合内动作计数（用于"回合内重复执行"）
        self.log = []
        self._inst_counter = 0
        self.action_counts = {}      # {inst: 本局行动次数}（豹式坦克 A 型等按次数成长）
        self.counter_hidden_spend = {'self': 0, 'opp': 0}  # 反制激活扣费对敌方观察隐藏
        self.ambush_used_turn = {}    # 实例 -> 上次使用伏击的回合
        self.smoke_loss_orders = {'self': [], 'opp': []}  # 本回合震慑冲击的指令实例
        self.shadow_strike_pending = {'self': [], 'opp': []}  # 当前回合结束时给原目标烟幕
        self.temporary_action_costs = {'self': [], 'opp': []}  # 本回合指令行动费修正账
        # goal 轮 72：本回合**部署费**修正账（`ijn_akagi`「使其本回合具有 -2 花费」），回合末归还
        self.temporary_costs = {'self': [], 'opp': []}

    # ── 实例管理 ──────────────────────────────────────────────
    def new_instance(self, card_id, owner, zone=HAND):
        self._inst_counter += 1
        inst = Instance('%s#%d' % (card_id, self._inst_counter), card_id, owner, zone)
        # 轮 295：「在卡组中的回合数」账本——进卡组时记当前回合（其它区保持 None）。
        if zone == 'deck':
            inst.deck_entered_turn = getattr(self, 'turn', 1)
        return inst

    def all_instances(self):
        out = []
        for player in self.players.values():
            out.extend(player.hand)
            out.extend(player.deck)
            out.extend(player.discard)
            out.extend(player.units_on_board())
        return out

    def find(self, inst_id):
        for inst in self.all_instances():
            if inst.inst == inst_id:
                return inst
        return None

    # ── 回槽／槽位 ────────────────────────────────────────────
    def start_turn(self, side='self', extra_slots=0):
        """回合开始：**自然增长只到 12**（卡牌效果才可突破到 24），指挥点回满。"""
        self.active = side
        player = self.players[side]
        # 自然增长封顶 12；卡牌带来的额外槽（extra_slots）才可越过 12 直到硬上限 24。
        player.slots = min(player.slots + (1 if player.slots < SLOT_MAX.value else 0) + extra_slots, SLOT_HARD_CAP.value)
        player.command_points = player.slots
        self.counter_hidden_spend[side] = 0  # 该方新回合补满后清除上一轮隐藏扣费
        self.action_index = 0
        self.log.append(('turn_start', side, self.turn, player.command_points))
        # 第 28 轮：牌文写明的「下个友方回合开始时，将其返回战场／手牌」在此时机结算
        # （位置与状态口径＝所有者裁定 R27／R28；见 `removal_rules`）。
        try:
            import removal_rules as _rr
            _rr.on_turn_start(self, side)
        except Exception:                                      # noqa: BLE001
            pass

    def spend(self, side, amount):
        player = self.players[side]
        if amount > player.command_points:
            return False
        player.command_points -= amount
        return True

    # ── 合法性检查（未建模即抛错）────────────────────────────
    def claim_frontline(self, side, index):
        """占用前线某格：返回 (可否, 原因)。

        前线共 5 格，同一时刻仅一方占线。PLAYER-057：敌方占线时，
        不存在可供己方加入的前线空位。

        `index=None`（不指定格位，取第一个空格）**同样是一次占线**：
        独占判据与是否给出格位无关，所以这里一并检查（调用方的格位合法性
        仍由调用层在传了显式 index 时先验）。
        """
        player = self.players[side]
        other = self.players['opp' if side == 'self' else 'self']
        if index is not None and not (0 <= index < len(player.frontline)):
            return False, '前线没有第 %s 格' % index
        if any(unit is not None for unit in other.frontline):
            return False, '前线已被对方占据（同一时刻仅一方占线）'
        player.occupied_frontline = True
        return True, ''

    def lane_capacity(self, zone):
        if zone not in LANE_CAPACITY:
            raise Undecidable('没有 %s 战线的容量规则' % zone, 'missing:lane-capacity')
        return LANE_CAPACITY[zone]

    def __repr__(self):
        me, op = self.players['self'], self.players['opp']
        return ('<State turn=%d active=%s | 我方 CP=%d/%d 槽=%d HQ=%d 手=%d 支援=%d 前线=%d'
                ' | 敌方 HQ=%d>' % (
                    self.turn, self.active, me.command_points, me.slots, me.slots, me.hq,
                    len(me.hand), len(me.units_on_board()), len(me.units_on_board()),
                    op.hq))


def preferred_slots(gs, side, zone):
    """`side` 可用的 `zone` 格位（升序）。

    **前线独占**：对方已占线时返回 `[]`——前线是双方之间的单一战线，同一时间只允许
    一方占领，对方占线时不存在可供己方加入的前线空位（官方 The Frontline／项目规则
    手册·战线；与 `claim_frontline`、`turn_flow` 的「遥远的桥」分支同口径）。
    支援阵线不受此限。
    """
    player = gs.players[side]
    other = gs.players['opp' if side == 'self' else 'self']
    if zone == FRONTLINE and any(unit is not None for unit in other.frontline):
        return []
    return [index for index, cell in enumerate(player.lane(zone)) if cell is None]


def frontline_joinable(gs, side):
    """`side` 现在还能不能**加入**前线（＝对方没有占线）。

    与 `preferred_slots` 的差别在**己方已占线**时：这时己方前线还有空格，
    「移至前线时，将复制加入同一阵线」这类效果必须在**已占线内**继续落位，
    因此不能用「空格数」当加入判据。
    """
    other = gs.players['opp' if side == 'self' else 'self']
    return not any(unit is not None for unit in other.frontline)


def frontline_occupied_by(gs, side):
    """`side` 是否已占领前线（己方前线上有单位）。"""
    return any(unit is not None for unit in gs.players[side].frontline)
