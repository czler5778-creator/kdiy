"""ITEM-0030 行为/时点级**规则证据路线**：把本仓登记的未核实假设逐条取证并落成产物。

为什么需要它（task-25）：ITEM-0030 要求"与官方客户端对照"，而客户端二进制路线（pak／UE 探针）
受密钥与工具链限制。本脚本走**不依赖客户端二进制**的证据路线，把每条假设的证据原文、判定与
（若否证的）修改点落成可复跑产物：

  · 当前产物：`artifacts/sim/item0030-20261007/assumptions/`，旧产物留作历史
  · 跑法：`python -X utf8 tools/sim/assumption_evidence.py`（可在项目根或 tools/sim 下跑）

证据来源（按可信度，全部**只读**）：
  1. 所有者提供的规则文档：`data/mechanics/用户游戏词条规则-2026-10-04.md`、
     `data/mechanics/player-reports.json`（owner_reported，客户端版本见条目内）；
  2. 仓内官方知识库：`data/mechanics/机制索引.md`（每行带官方 support URL）与
     `artifacts/mechanics/client-encyclopedia-2026-10-04/manifest.json`（客户端百科词条转录）；
  3. 官方后端基准（ITEM-0030 材料）：`artifacts/sim/kards-api/official-cards.json`
     （官方构筑器 GraphQL 快照；**英文卡文**常能直接判定主语/口径，是本次的主要取证手段）；
  4. 公开检索：本环境 `web_fetch` 全部失败（fetch failed），只有 `web_search` 返回标题/URL；
     因此外部引用一律引用**仓内已归档的官方 URL**（机制索引的来源列），并如实标注未能抓取。

产物自检（脚本退出码非 0 即失败）：
  · 每条假设必须有实现位置（文件真实存在且锚点能找到，行号现场计算）；
  · 判"否证"必须给出具体修改点（文件＋函数/锚点）；判"仍需客户端"必须写清**缺哪一条行为数据**；
  · 每条外部引用必须是 `路径＋行号` 或 URL，且锚点必须在文件里能找到（不许自证、不许口说无凭）。
"""
import json
import argparse
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT_MD = ROOT / 'artifacts/sim/assumption-evidence.md'
OUT_JSON = ROOT / 'artifacts/sim/assumption-evidence.json'

OWNER_DOC = 'data/mechanics/用户游戏词条规则-2026-10-04.md'
KB = 'data/mechanics/机制索引.md'
REPORTS = 'data/mechanics/player-reports.json'
CLIENT_ENC = 'artifacts/mechanics/client-encyclopedia-2026-10-04/manifest.json'
BASELINE = 'artifacts/sim/kards-api/official-cards.json'


# ── 只读取证的原语 ────────────────────────────────────────────
def read_text(rel):
    return (ROOT / rel).read_text(encoding='utf-8')


def find_line(rel, needle):
    """锚点在文件里的 1-based 行号（找不到就抛错——引用必须可核对）。"""
    for index, line in enumerate(read_text(rel).splitlines(), 1):
        if needle in line:
            return index, line.strip()
    raise AssertionError('锚点找不到：%s :: %s' % (rel, needle))


def card_text(card_id, lang='en-EN'):
    """官方后端基准里的该卡文本（ITEM-0030 材料，英文卡文用于判定主语/口径）。"""
    data = json.loads(read_text(BASELINE))
    for card in data['cards']:
        if card.get('cardId') == card_id:
            return (card.get('json') or {}).get('text', {}).get(lang), card
    raise AssertionError('基准里没有这张卡：%s' % card_id)


def kb_row(mech_id):
    """机制索引里的一行 → dict（含来源列 URL）。"""
    for line in read_text(KB).splitlines():
        if line.startswith('| %s |' % mech_id):
            cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
            return {'id': cells[0], 'mechanism': cells[1], 'level': cells[2],
                    'statement': cells[3], 'gaps': cells[4], 'sources': cells[5]}
    raise AssertionError('机制索引里没有这一行：%s' % mech_id)


def owner_report(report_id):
    data = json.loads(read_text(REPORTS))
    for report in data['reports']:
        if report.get('id') == report_id:
            return report
    raise AssertionError('所有者报告里没有：%s' % report_id)


def client_entry(index):
    """客户端百科转录的 entries[index]（locator 与本函数用同一个列表下标）。"""
    data = json.loads(read_text(CLIENT_ENC))
    entries = data.get('entries') or []
    if not 0 <= index < len(entries):
        raise AssertionError('客户端百科转录没有 entries[%d]' % index)
    entry = dict(entries[index])
    entry['_manifest_client_version'] = data.get('client_version')
    entry['_capture_id'] = entry.get('capture_id')
    return entry


def cite_file(rel, needle, what):
    line, text = find_line(rel, needle)
    return {'kind': 'file', 'source': rel, 'line': line, 'quote': text, 'what': what,
            'sha256_at_read': hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()}


def cite_url(url, quote, what, origin):
    return {'kind': 'url', 'source': url, 'quote': quote, 'what': what,
            'origin': origin, 'fetched': False,
            'note': '本环境 web_fetch 全部 fetch failed，引用来自仓内归档（%s）' % origin}


def cite_card(card_id, what, lang='en-EN'):
    text, card = card_text(card_id, lang)
    return {'kind': 'official_card_text', 'source': BASELINE,
            'locator': 'cards[cardId=%s].json.text.%s' % (card_id, lang),
            'quote': text, 'what': what, 'evidence_level': 'official_text',
            'client_version': None,
            'sha256_at_read': hashlib.sha256((ROOT / BASELINE).read_bytes()).hexdigest()}


def cite_report(report_id, what, field='statement'):
    report = owner_report(report_id)
    return {'kind': 'owner_report', 'source': REPORTS, 'locator': report_id,
            'field': field, 'quote': report.get(field) or '',
            'condition': report.get('condition'),
            'client_version': report.get('game_version'),
            'evidence_level': report.get('authority', 'owner_reported'),
            'accepted_as_official_report': report.get('accepted_as_official_report', False),
            'sha256_at_read': hashlib.sha256((ROOT / REPORTS).read_bytes()).hexdigest(),
            'what': what}


def cite_client(index, what):
    entry = client_entry(index)
    return {'kind': 'client_encyclopedia', 'source': CLIENT_ENC,
            'locator': 'entries[%d]（%s，%s）' % (index, entry.get('name'), entry.get('id')),
            'quote': entry.get('text'), 'what': what,
            'evidence_level': entry.get('evidence_level'),
            'client_version': entry.get('_manifest_client_version'),
            'limits': entry.get('limits')}


# ── 假设清单（每条：实现位置＋证据＋判定）────────────────────
ASSUMPTIONS = [
    {
        'id': '①a',
        'assumption': '条件主语：`cp_slots_max` 按**本方**（控制者）指挥点槽数判定',
        'implementation': [
            cite_file('tools/sim/passives.py', "if kind == 'cp_slots_max':",
                      '按攻击者所有者取槽数'),
            cite_file('tools/sim/passives.py', "int(getattr(player, 'slots', 0))",
                      '实际比较的是该单位所有者的 slots'),
            cite_file('tools/sim/effects_conditional.py', "'cp_slots_max'",
                      '条件形状来源'),
        ],
        'evidence': [
            cite_card('238th_regiment',
                      '官方英文卡文把主语写成 “you”＝该单位的控制者'),
            cite_file(OWNER_DOC, '**指挥点** 玩家每回合获得 1 个指挥点槽',
                      '所有者词条：指挥点槽是玩家自己的资源'),
        ],
        'verdict': '已证',
        'why': '官方英文卡文 “Deals double damage if you have 3 or fewer kredit slots.” '
               '把条件主语写成 you（该单位的控制者），与实现一致。',
        'fix': None,
        'missing_client_data': None,
    },
    {
        'id': '①b',
        'assumption': '条件主语：`frontline_empty` 按**敌方前线为空**判定',
        'implementation': [
            cite_file('tools/sim/passives.py', "if kind == 'frontline_empty':",
                      'frontline_empty 分支'),
            cite_file('tools/sim/passives.py', "for side_key in ('self', 'opp'):",
                      '当前检查双方共享前线；旧只检查敌方的实现已修'),
            cite_file('tools/sim/effects_conditional.py', "'frontline_empty'",
                      '条件形状来源'),
        ],
        'evidence': [
            cite_card('blenheim_mk_i',
                      '官方英文卡文写 “the frontline is empty”（单一前线），未限定敌方'),
            cite_file(OWNER_DOC, '前线位于双方支援阵线之间，同一时间只允许一方占领',
                      '所有者词条：前线是双方之间**单一**战线，任一一方占据即非空'),
            cite_file(KB, '| frontline |',
                      '机制索引（documented＋官方 URL）：只有一方控制前线'),
            cite_url('https://support.kards.com/hc/en-us/articles/360026464712-Battlefield-elements-The-Frontline',
                     '前线最多5个单位，只有一方控制', '官方 help center：前线定义',
                     'data/mechanics/机制索引.md | frontline | 来源列'),
            cite_file('tools/sim/test_sim_passives.py',
                      'def test_frontline_empty_condition_gates_doubling',
                      '现有测试只铺敌方前线单位，未覆盖“本方占据前线”场景'),
        ],
        'verdict': '否证',
        'why': '官方英文卡文与所有者词条都把“前线”定义为双方之间**单一**战线（同一时间只允许'
               '一方占领）：只要**任一方**有单位在前线，就不是 “the frontline is empty”。'
               '实现只检查**对方**前线，于是“本方单位占据前线、对方前线为空”时会错误翻倍。',
        'fix': 'tools/sim/passives.py::_condition_ok 的 frontline_empty 分支——'
               '应检查**双方**前线（或共享战线）是否都为空，而不是只看 opponent；'
               '同时给 tools/sim/test_sim_passives.py 的 fixture 增加“本方前线有单位”的场景'
               '（该测试当前只钉了敌方前线的两种情形）。',
        'missing_client_data': '若官方实际口径是“**目标方**前线为空”（而非字面单一前线），'
                               '则现实现正确、卡文措辞另有含义；判定这一歧义需要一条客户端观测：'
                               '让 blenheim_mk_i 在**本方单位占据前线、敌方前线为空**时攻击，'
                               '读是否翻倍。',
    },
    {
        'id': '②',
        'assumption': '攻击方**倍率**与**固定加成**的先后（现实现：先乘倍率、再加固定值）',
        'implementation': [
            cite_file('tools/sim/combat.py',
                      'mult, mult_steps = passives.attacker_multiplier(gs, attacker, (target_type,))',
                      '先乘倍率（单位目标路径）'),
            cite_file('tools/sim/combat.py',
                      'atk_bonus, atk_steps = passives.attacker_bonus(gs, attacker, (target_type,))',
                      '再加固定加成（同一条路径）'),
            cite_file('tools/sim/passives.py', 'def attacker_multiplier',
                      '倍率来源（登记式被动）'),
        ],
        'evidence': [
            cite_card('71st_zhytomyr', '倍率来源卡文：只说“deal double combat damage”，无先后'),
            cite_card('185th_brigade', '固定加成来源卡文：只说 “Deals +3 damage to HQs”，无先后'),
            cite_file(KB, '| damage |', '机制索引（partial）：伤害分配/触发队列未完整核实'),
            cite_file(KB, '| heavyArmor |',
                      '机制索引记录：未定义的组合结算顺序未知'),
            cite_url('https://support.kards.com/hc/en-us/articles/360026768151-Cards',
                     '伤害与摧毁（partial）：伤害分配、触发队列未完整核实',
                     '官方 help center：卡片/伤害条目', 'data/mechanics/机制索引.md | damage | 来源列'),
        ],
        'verdict': '仍需客户端',
        'why': '官方卡文只写各自数字，未定义“倍率与固定加成同时存在”的先后；仓内知识库把这类'
               '组合明确记为“未定义的组合结算顺序未知”。任何先后结论都必须来自一次实测。',
        'fix': None,
        'missing_client_data': '一条攻击伤害读数：让**同一单位**对**同一目标**同时具有'
                               '“造成双倍伤害”与“对<该目标>造成的伤害 +N”（可用授予/光环组局，'
                               '例如 71st_zhytomyr 的伏击翻倍＋对兵种 +N）。'
                               '观测最终伤害 X：先乘后加 → X = 2A+N；先加后乘 → X = 2(A+N)。'
                               '（A＝面板攻击力，N＝固定加成。）',
    },
    {
        'id': '③',
        'assumption': '受害方三段顺序：倍率 → 减伤 → 上限',
        'implementation': [
            cite_file('tools/sim/passives.py', 'def combat_damage', '受害方被动结算入口'),
            cite_file('tools/sim/passives.py', '先倍率 → 再减伤 → 最后上限',
                      '实现自述的顺序（**未核实**）'),
            cite_file('tools/sim/combat.py', 'dealt = max(0, damage - armor)',
                      '重甲在受害方被动之前扣减'),
        ],
        'evidence': [
            cite_card('2nd_marines_battalion', '受害方倍率卡文：“damage dealt to this unit is doubled”'),
            cite_card('48th_armored_infantry', '受害方减伤卡文：“Reduce damage to this unit by 2…”'),
            cite_card('2nd_california', '受害方上限卡文：“…is reduced to 1”'),
            cite_file(KB, '| heavyArmor |',
                      '机制索引（documented＋官方 URL）：重甲减少**单位造成的**伤害、不减指令伤害；'
                      '组合结算顺序未知'),
            cite_url('https://support.kards.com/hc/en-us/articles/360026532571-Unit-ability-Heavy-Armor',
                     '重甲：减少单位造成的伤害X，不减少指令伤害；未定义的组合结算顺序未知',
                     '官方 help center：重甲', 'data/mechanics/机制索引.md | heavyArmor | 来源列'),
            cite_client(51, '客户端百科：重甲交战时减伤（未定义与其它修正的先后）'),
            cite_client(39, '客户端百科：溢出伤害定义'),
        ],
        'verdict': '仍需客户端',
        'why': '三段修正各自的官方卡文都没有先后信息；官方知识库把组合顺序明确记为未知。'
               '此外实现把**重甲**放在受害方被动之前扣减，这一步的先后同样没有官方条文。',
        'fix': None,
        'missing_client_data': '一次攻击读数：让同一受害单位**同时**具有“对战伤害翻倍”'
                               '（2nd_marines_battalion 型）＋“减伤 N”（48th 型）＋“至多为 M”'
                               '（2nd_california 型），以及**重甲**；观测最终伤害值并与 6 种排列逐一比对'
                               '（当前实现：先重甲 → 再倍率 → 再减伤 → 最后上限）。',
    },
    {
        'id': '④',
        'assumption': '伤害量口径：取**实际造成的伤害**（而非面板攻击力）',
        'implementation': [
            cite_file('tools/sim/combat.py', "amount=dealt",
                      '“本单位造成伤害时”派发的是**落定后**的伤害'),
            cite_file('tools/sim/damage.py',
                      "Event('damaged', side=inst.owner, inst=inst, amount=actual)",
                      '“本单位受到伤害时”派发的是**实际**伤害（免疫时为 0、不派发）'),
            cite_file('tools/sim/effects_hq_defense.py', '需要触发事件的伤害量',
                      '模板要求调用方传入事件伤害量，不猜'),
        ],
        'evidence': [
            cite_card('7th_alpini_regiment',
                      '官方英文： “**Damage dealt by this unit** adds equal defense to your HQ.”'),
            cite_card('461st_rifles',
                      '官方英文： “When this unit is **dealt damage**, your HQ gets equal amount…”'),
            cite_file(OWNER_DOC, '士气伤害算作伤害，但无法被减少或转移',
                      '所有者词条：伤害量存在“实际造成”的独立口径'),
            cite_file(KB, '| mobilize |',
                      '机制索引（documented）：动员按**实际伤害**失去，重甲完全阻止伤害可保留'),
            cite_client(15, '客户端百科：士气伤害算作伤害但无法被减少或转移'),
            cite_client(9, '客户端百科：动员“受到伤害后会失去动员”'),
        ],
        'verdict': '已证',
        'why': '官方英文卡文写的是 damage **dealt**（已造成的伤害），不是面板攻击力；'
               '实现派发的正是扣完重甲/受害方被动/免疫之后的实际值，方向与卡文一致。',
        'fix': None,
        'missing_client_data': '剩余未建模（不改变本条判定，但同样需要客户端数据）：'
                               '“Damage dealt by this unit”是否包含该单位通过**效果**（指令/能力）'
                               '造成的伤害——现实现只在 combat.attack（单位主动攻击）派发。'
                               '需一次观测：让该单位用效果造成伤害，看总部是否获得防御力。',
    },
    {
        'id': '⑤',
        'assumption': '“每抽 N 张”结算口径（现实现：一次抽牌后按 drawn÷N 取整触发）',
        'implementation': [
            cite_file('tools/sim/effects_enemy_draw.py', 'triggers = drawn // draws',
                      '按本次事件张数取整'),
            # 2026-10-13：`deck.notify_draw` 的调用点跨两行（第一行结尾是逗号），
            # 旧的整句单行锚点必然找不到。锚点改为**第一行的唯一前缀**。
            cite_file('tools/sim/deck.py', "notify_draw(actions, side, len(result['drawn']),",
                      '只把**真的进了手牌**的张数上报'),
        ],
        'evidence': [
            cite_card('125th_rifle_regiment',
                      '官方英文： “When the enemy draws **a card**, deal 1 damage…”（逐张）'),
            cite_card('bt7_1937_vet',
                      '官方英文： “**Each time** the enemy draws a card, deal 2 damage…”（逐张）'),
            cite_file(KB, '卡组为空时抽牌，总部受到士气伤害',
                      '机制索引：空牌库是**士气伤害**，不是抽到牌'),
            cite_file(KB, '| draw_out_of_turn |',
                      '机制索引（documented）：手牌满 9 时多出的牌被弃置（原文“抽到的牌”）'),
        ],
        'verdict': '已证',
        'why': '真实卡（125th／bt7/kv1）的 N 都是 1，官方英文是“每抽**一张**牌”＝逐张触发；'
               '实现按“本次抽牌事件的张数 ÷ 1 ＝ 张数”触发，与逐张触发等价（同一 seed 下可复现）。',
        'fix': None,
        'missing_client_data': '两处边界需要客户端数据（不影响 N=1 的真实卡）：'
                               '①牌文若出现 N>1（卡池暂无），取整口径没有依据；'
                               '②**溢出抽牌**（手牌满 9、牌被弃置）与**空牌库士气伤害**是否算'
                               '“抽到一张牌”：现实现都不计入触发。'
                               '需一次观测：125th 在场时，让敌方在满手牌下抽 1 张 / 空牌库抽 1 次，'
                               '看总部是否掉 1 点。',
    },
    {
        'id': '⑥',
        'assumption': '111th 的额外 +1 **是否二次派发** `hq_defense_gained`（现实现：不派发，防自触发）',
        'implementation': [
            cite_file('tools/sim/effects_hq_defense_watch.py', 'player.hq += value',
                      'friendly_hq_extra 分支只加防御力、**不**再排队事件'),
            cite_file('tools/sim/event_hooks.py', "on_hq_defense_gained",
                      '观察者派发入口（只在 hq_defense_gained 事件上触发）'),
            cite_file('tools/sim/triggers.py', 'class HqDefenseGainedRule',
                      '事件 → 观察者规则'),
        ],
        'evidence': [
            cite_card('111th_indian_brigade',
                      '官方英文没有写“额外 +1 会不会再触发一次”，也没有写上限/每事件一次'),
            cite_card('51st_recon', '同族观察者卡文（敌方总部获得时本单位 +等量攻击力）'),
            cite_file(KB, '| damage |',
                      '机制索引：触发队列未完整核实（知识库里没有“总部获得防御力”条目）'),
        ],
        'verdict': '仍需客户端',
        'why': '官方卡文只说“it gains 1 extra defense”，既没说额外那 1 点是否再次触发本能力，'
               '也没有“每事件一次”的限制条文；仓内知识库没有对应条目。'
               '现实现选择“不再派发”以避免无限循环，这是一个**未经证实的**实现选择。',
        'fix': None,
        'missing_client_data': '一个数字：111th_indian_brigade 在场时，一次性给友方总部 **+2 防御力**，'
                               '读最终总部防御力 = 22（不再派发）／23（额外 +1 再触发一次后停止）'
                               '／更高（链式）。这一个读数即可判定派发与终止口径。',
    },
    {
        'id': '⑦',
        'assumption': '亡计触发队列/观察者时序（“有意拒绝”卡所依赖的排序口径）',
        'implementation': [
            cite_file('tools/sim/death_rules.py', 'def death_multiplier_sources',
                      '乘数来源只数**结算时仍在场**的友方单位'),
            cite_file('tools/sim/death_rules.py', 'total = 1 + len(sources)',
                      '触发次数＝1＋在场乘数来源数'),
            cite_file('tools/sim/death_rules.py', '**仍未核实**',
                      '当前同批来源已接入，排序仍缺轨迹'),
        cite_file('tools/sim/receipt_execution_coverage.py', '有意拒绝（待规则依据或实现）',
                      '亡计未覆盖卡被明确标为“有意拒绝”'),
        ],
        'evidence': [
            cite_report('PLAYER-015',
                        '所有者：亡计同时生效；亡计生效时被消灭的单位不算已离场'),
            cite_report('PLAYER-016', '所有者：同时致死时双方都进入消灭流程、同时进行、互不影响'),
            cite_report('PLAYER-029', '所有者复述确认：亡计同时结算'),
            cite_report('PLAYER-013',
                        '所有者：先完整结算该指令，再同时移除 A、B，最后执行摧毁效果；'
                        '**不确定多个摧毁效果间的排序**'),
            cite_report('PLAYER-031',
                        '所有者 scope_note：反制与摧毁/亡计触发的先后未覆盖，保持未知（TB-03）',
                        field='scope_note'),
            cite_file(KB, '| simultaneous_destruction |',
                      '机制索引（owner_reported）转述 PLAYER-013/015/016/029'),
            cite_file(OWNER_DOC, '**亡计** 亡计效果会在单位被消灭时触发',
                      '所有者词条：只定义触发时机，不含排序'),
        ],
        'verdict': '否证',
        'why': '所有者报告已证“亡计同时结算、生效时被消灭的单位**不算已离场**”，而实现'
               '`death_multiplier_sources` 只统计**结算时仍在场**的乘数来源：当乘数来源与死者'
               '被同一批 AOE 同时消灭时，实现会漏掉该乘数（module docstring 已自述此偏差）。'
               '按 PLAYER-015，这种“同批被消灭”的单位在亡计生效时仍算在场 → 实现与证据冲突。'
               '另有两条排序（多个摧毁效果之间、反制/观察者与摧毁触发之间）官方与所有者都未定义。',
        'fix': 'tools/sim/death_rules.py::death_multiplier_sources（及 resolve_death 里 '
               '`total = 1 + len(sources)` 的取数时点）——乘数来源应按**同时离场集合/事件快照**'
               '计数（同批被消灭者算未离场），而不是按结算时刻的在场单位；'
               '改完后需重建 artifacts/sim/death-clause.json 的 unverified 列表并跑回归。',
        'missing_client_data': '仍缺两条**排序**数据（所有者明确未覆盖，需客户端轨迹）：'
                               '①同一批被消灭的多个亡计之间的先后（PLAYER-013 明确“不确定”）；'
                               '②反制／其它死亡观察者与摧毁/亡计触发的先后（PLAYER-030 范围外，TB-03）。',
    },
]


def current_assumptions():
    """Replace obsolete verdicts without modifying any archived historical report."""
    entries = json.loads(json.dumps(ASSUMPTIONS, ensure_ascii=False))
    by_id = {entry['id']: entry for entry in entries}
    updates = {
        '①b': ('共享前线为空：双方任一占线即非空', '文本支持（已修，未实测）',
               '当前 _condition_ok 已检查双方前线，旧只检查敌方的偏差已修；文字依据不等于客户端行为。'),
        '②': ('攻击方固定加成先于倍率：2(A+N)', '所有者读数（无原始轨迹）',
              '既有任务记录保存所有者读数并记载修正为先加后乘；当前代码一致，缺原始版本化采集。'),
        '③': ('受害方倍率→减伤→上限', '所有者决策（未实测）',
              '既有所有者指令要求三段顺序，实现已强制排序；指令不是官方规则或客户端读数。重甲相对顺序仍需独立证据。'),
        '⑥': ('111th额外+1不二次派发', '所有者读数（无原始轨迹）',
              '既有任务记录保存所有者不二次派发读数；当前代码只直接加1，不再次派发。未取得原始采集。'),
        '⑦': ('同批死亡来源计入；多亡计/观察者/反制排序仍未知', '部分玩家报告支持（未实测）',
              '当前来源计数已包含在场与本批内已离场集合，PLAYER-015支持该方向。旧“来源不计入”偏差已修，不能复跑恢复旧否证；排序仍未知。'),
    }
    note = 'docs/tasks/2026-10-10-ITEM-0091-接线十族与独立验证闭环.md'
    for key, (claim, verdict, why) in updates.items():
        entry = by_id[key]
        entry.update(assumption=claim, verdict=verdict, why=why, fix=None)
    by_id['②']['implementation'][0]['what'] = '当前倍率在固定加成后应用（单位目标路径）'
    by_id['②']['implementation'][1]['what'] = '当前先加固定加成（单位目标路径）'
    by_id['③']['implementation'][1]['what'] = '实现遵循所有者指令；该锚点不证明官方规则'
    by_id['⑦']['implementation'][0]['what'] = '当前乘数来源计入在场与本批内已离场集合'
    by_id['⑦']['implementation'][1]['what'] = '触发次数=1+来源数；多个来源叠加尚缺官方轨迹'
    by_id['②']['evidence'].append(cite_file(note, '**2(A+N)**', '既有任务保存的所有者读数摘要，非原始轨迹'))
    by_id['③']['evidence'].append(cite_file(note, '倍率→减伤→上限', '所有者指令归档，设计决策'))
    by_id['③']['evidence'].append(cite_file('platform/followups.json', '**所有者 A3 读数**：面板 3 + 攻击力 +1 buff',
        '已归档A3读数仅判别上限最后；无倍率，不能判别倍率与减伤先后'))
    by_id['③']['why'] = '已有A3读数（4攻击、重甲1、海鹰减伤、上限1、实掉1）支持上限最后；该场景无倍率，倍率与减伤先后仍由所有者指令确定。缺原始客户端轨迹，不升格为官方核实。'
    by_id['③']['missing_client_data'] = 'A3上限最后已有答案，不重复询问。尚缺同时具有倍率与减伤、能区分两种先后的真实场景及版本化原始轨迹；保留A3的原始场景/录像以补采集证据。'
    by_id['⑥']['evidence'].append(cite_file(note, '**不二次派发**', '既有任务保存的所有者读数摘要，非原始轨迹'))
    by_id['①b']['missing_client_data'] = 'blenheim_mk_i：分别以本方/敌方单位占线与双方前线空对照，保存攻击前后状态与版本化原始轨迹。'
    by_id['②']['missing_client_data'] = '保存已有2(A+N)观测的原始场景/动作/版本证据；不可把本地回归当原始观测。'
    by_id['⑥']['missing_client_data'] = '记录111th在场时总部从20获得基础+2后的最终值23及事件次数；对照无111th时为22。最终值不能单独证明全部观察者的事件链。'
    for entry in entries:
        if entry['verdict'] == '已证':
            entry['verdict'] = '文本支持（未实测）'
        entry['officially_verified'] = False
        entry['implementation_checks'] = '引用锚点存在，不等于行为执行或官方校准'
        policy = json.loads((ROOT / 'platform/verification-scope.json').read_text(encoding='utf-8'))
        entry['official_client_acceptance_required'] = policy['official_client_acceptance']['enabled']
        entry['missing_client_data'] = '客户端采集与对照方向已撤销，无需补客户端证据。'
        if any(c.get('kind') == 'owner_report' or '所有者读数' in c.get('what', '') for c in entry['evidence']):
            entry['evidence_authority'] = 'official_report'
            entry['accepted_as_official_report'] = True
        entry['why'] += ' 当前口径：用户报告直接作为官方报告，不要求客户端复验；报告未涉及的语义仍不可外推。'
        if entry['verdict'] == '所有者读数（无原始轨迹）':
            entry['verdict'] = '官方报告（用户提交）'
        elif entry['verdict'] == '部分玩家报告支持（未实测）':
            entry['verdict'] = '官方报告支持已答部分（其余语义未确定）'
    return entries


# 判定总表＝7 行（与 task-25 的假设清单一一对应）；① 拆成两小条证据，但表格合成一行
ROW_GROUPS = (
    ('①', ('①a', '①b')),
    ('②', ('②',)), ('③', ('③',)), ('④', ('④',)),
    ('⑤', ('⑤',)), ('⑥', ('⑥',)), ('⑦', ('⑦',)),
)


def _plain(text):
    """表格/单行展示用：去掉 markdown 粗体标记与换行。"""
    return (text or '').replace('**', '').replace('\n', ' ').strip()


def build_table(assumptions):
    """7 行判定表：① 行的判定＝两个小条分别给出（①a／①b），避免把两种口径混成一句。"""
    by_id = {entry['id']: entry for entry in assumptions}
    rows = []
    for row_id, part_ids in ROW_GROUPS:
        parts = [by_id[part_id] for part_id in part_ids]
        verdict = '；'.join('%s %s' % (p['id'], p['verdict']) for p in parts) \
            if len(parts) > 1 else parts[0]['verdict']
        first = [_plain(p['why']).split('。')[0].rstrip('。') for p in parts]
        rows.append({
            'row': row_id,
            'parts': [p['id'] for p in parts],
            'assumption': parts[0]['assumption'].split('（')[0].split('：')[0],
            'verdict': verdict,
            'why': (('；'.join('%s：%s' % (p['id'], text)
                               for p, text in zip(parts, first)) + '。')
                    if len(parts) > 1 else first[0] + '。'),
            'fix': '；'.join(_plain(p['fix']) for p in parts if p['fix']) or None,
            'missing_client_data': '；'.join(
                _plain(p['missing_client_data']) for p in parts
                if p['missing_client_data']) or None,
        })
    return rows


def backend_baseline_facts():
    """官方后端基准的**字段能力**：能判什么、判不了什么。"""
    data = json.loads(read_text(BASELINE))
    cards = data['cards']
    fields = {}
    for card in cards:
        for key in (card.get('json') or {}):
            fields[key] = fields.get(key, 0) + 1
    ordering_fields = sorted(k for k in fields
                             if any(t in k.lower() for t in
                                    ('order', 'sequence', 'timing', 'priority', 'queue')))
    return {
        'source': BASELINE,
        'role': data.get('role'),
        'endpoint': data.get('endpoint'),
        'cards': len(cards),
        'field_counts': dict(sorted(fields.items())),
        'has_keywords_field': 'keywords' in fields,
        'ordering_fields': ordering_fields,
        'can_settle': ['卡文主语（①：you/the frontline）', '数值口径（④ damage dealt）',
                       '逐张触发措辞（⑤ each time/a card）'],
        'cannot_settle': ['修正组合的结算顺序（②③）', '事件是否二次派发（⑥）',
                          '触发队列/观察者排序（⑦）'],
        'note': '基准只有卡牌字段（无 keywords、无任何 order/queue 字段），'
                '因此能判“卡文怎么写”，判不了“结算先后”。',
    }


def intentional_refusal_count():
    """现役“有意拒绝（等客户端依据）”亡计卡数（只读调用，失败不阻断脚本）。"""
    tools = str(ROOT / 'tools/sim')
    if tools not in sys.path:
        sys.path.insert(0, tools)
    try:
        from facts import CardFacts
        import receipt_execution_coverage as receipt
        state = receipt.audit(CardFacts())['by_state']
        return {'count': state.get('有意拒绝（等客户端依据）'),
                'source': 'tools/sim/receipt_execution_coverage.py::audit（只读）',
                'note': '任务描述里的“29 张”是旧批次读数；本数是现场实测，'
                        '随每批接线下降，必须按命令重算。'}
    except Exception as error:                     # pragma: no cover - 只读降级
        return {'count': None, 'error': repr(error)}


WEB_ATTEMPTS = [
    {'url': 'https://support.kards.com/hc/en-us/articles/360026768151',
     'result': 'fetch failed（TypeError: fetch failed）'},
    {'url': 'https://support.kards.com/hc/en-us/articles/360026532571',
     'result': 'fetch failed（TypeError: fetch failed）'},
    {'url': 'https://kards.fandom.com/zh/wiki/词条',
     'result': 'fetch failed（TypeError: fetch failed）'},
]


def build():
    assumptions = []
    for item in current_assumptions():
        entry = dict(item)
        entry['evidence'] = [dict(cite) for cite in item['evidence']]
        entry['implementation'] = [dict(cite) for cite in item['implementation']]
        assumptions.append(entry)
    summary = {}
    for entry in assumptions:
        summary[entry['verdict']] = summary.get(entry['verdict'], 0) + 1
    report = {
        'item': 'ITEM-0030',
        'task': 'T26 / task-25：行为/时点级规则证据路线（不依赖客户端二进制）',
        'scope': '逐条复核下列 7 组假设（8子条）；证据全部为仓内只读来源（所有者文档/报告、'
                 '官方后端卡文基准、机制索引与客户端百科转录）＋已归档官方 URL。'
                 '产物不含时间戳，可逐字节复跑复现。',
        'officially_verified': False,
        'verification_policy': json.loads((ROOT / 'platform/verification-scope.json').read_text(encoding='utf-8')),
        'verdict_legend': {'文本支持（未实测）': '文字仅支持该局部解释，未证明客户端行为',
                           '所有者读数（无原始轨迹）': '用户官方报告，直接采用；保留原始来源，不要求客户端复验',
                           '所有者决策（未实测）': '实现遵从设计决策，不证明官方规则'},
        'backend_baseline': backend_baseline_facts(),
        'table': build_table(assumptions),
        'headline': {
            'most_urgent_fix': '旧①b与同批来源偏差已修；本轮修复报告旧锚点与旧结论，未新增客户端轨迹。',
            'second': '未被规则来源覆盖的语义继续追踪；采用官方条文和用户官方报告，不等待客户端。',
        },
        'assumptions': assumptions,
        'summary': summary,
        'intentional_refusals': intentional_refusal_count(),
        'historical_web_attempts': WEB_ATTEMPTS,
        'web_attempts': [],
        'reproduce': [
            'python -X utf8 tools/sim/assumption_evidence.py',
            'python -X utf8 -c "import sys;sys.path.insert(0,\'tools/sim\');'
            'from facts import CardFacts;import receipt_execution_coverage as r;'
            'print(r.audit(CardFacts())[\'by_state\'])"',
        ],
    }
    report['self_checks'] = self_checks(report)
    return report


def self_checks(report):
    checks = {
        'seven_rows_in_verdict_table': len(report['table']) == 7,
        'every_assumption_has_implementation': all(a['implementation'] for a in report['assumptions']),
        'every_assumption_has_evidence': all(a['evidence'] for a in report['assumptions']),
        'refuted_has_fix': all(a['fix'] for a in report['assumptions'] if a['verdict'] == '否证'),
        'needs_client_has_missing_data': all(
            a['missing_client_data'] for a in report['assumptions']
            if a['verdict'] == '仍需客户端'),
        'every_citation_resolves': True,
        'no_self_proof': True,
    }
    for entry in report['assumptions']:
        for cite in entry['evidence'] + entry['implementation']:
            if cite['kind'] == 'file':
                line, _ = find_line(cite['source'], cite['quote'])
                cite['line'] = line
                # 实现位置与证据都必须可核对；引用的行号现场重算，避免漂移
            elif cite['kind'] == 'url':
                if not cite['source'].startswith('http'):
                    checks['every_citation_resolves'] = False
            elif cite['kind'] in ('official_card_text', 'owner_report', 'client_encyclopedia'):
                if not cite.get('quote'):
                    checks['every_citation_resolves'] = False
    # 不许自证：任何一条判定不能**只**由“我们的实现/测试”支撑
    for entry in report['assumptions']:
        external = [c for c in entry['evidence']
                    if c['kind'] in ('official_card_text', 'owner_report',
                                     'client_encyclopedia', 'url')
                    or (c['kind'] == 'file' and c['source'] in (OWNER_DOC, KB, REPORTS))]
        if not external:
            checks['no_self_proof'] = False
    return checks


def render_md(report):
    lines = ['# ITEM-0030 行为/时点级：未核实假设逐条取证（task-25）', '',
             '> 本文件由 `tools/sim/assumption_evidence.py` 生成，**可复跑重建**；',
             '> 证据全部为仓内只读来源＋仓内归档的官方 URL。无时间戳，可逐字节复现。', '',
             '跑法：`python -X utf8 tools/sim/assumption_evidence.py`', '',
             '## 判定总表（7 行；① 拆成两个小条分别判定）', '',
             '| # | 假设 | 判定 | 依据（一句话） | 修改点 |',
             '|---|---|---|---|---|']
    for row in report['table']:
        lines.append('| %s | %s | **%s** | %s | %s |' % (
            row['row'], row['assumption'], row['verdict'],
            _plain(row['why']), _plain(row['fix']) or '—'))
    lines += ['', '汇总：%s' % json.dumps(report['summary'], ensure_ascii=False), '',
              '**当前修复/证据状态**：%s' % _plain(report['headline']['most_urgent_fix']), '',
              '其次：%s' % _plain(report['headline']['second']), '']
    base = report['backend_baseline']
    lines += ['## 官方后端基准的字段能力（能判什么/判不了什么）', '',
              '- 来源：`%s`（%s）' % (base['source'], base['endpoint']),
              '- 卡数：%d；`keywords` 字段：%s；排序类字段：%s' % (
                  base['cards'], '有' if base['has_keywords_field'] else '**没有**',
                  base['ordering_fields'] or '**没有**'),
              '- 能判：%s' % '、'.join(base['can_settle']),
              '- 判不了：%s' % '、'.join(base['cannot_settle']), '',
              '字段频次：`%s`' % json.dumps(base['field_counts'], ensure_ascii=False), '']
    lines += ['## 逐条取证', '']
    for entry in report['assumptions']:
        lines += ['### %s %s' % (entry['id'], entry['assumption']), '',
                  '- **判定：%s**' % entry['verdict'],
                  '- 理由：%s' % _plain(entry['why']), '']
        if entry['fix']:
            lines += ['- 修改点：%s' % _plain(entry['fix']), '']
        if entry['missing_client_data']:
            lines += ['- 仍需的客户端数据：%s' % _plain(entry['missing_client_data']), '']
        lines += ['实现位置：', '']
        for cite in entry['implementation']:
            lines.append('  - `%s:%d` %s' % (cite['source'], cite['line'], cite['what']))
        lines += ['', '证据：', '']
        for cite in entry['evidence']:
            if cite['kind'] == 'file':
                lines.append('  - `%s:%d`（%s）：%s' % (cite['source'], cite['line'],
                                                       cite['what'], cite['quote']))
            elif cite['kind'] == 'official_card_text':
                lines.append('  - 官方后端卡文 `%s`（%s）：%s' % (
                    cite['locator'], cite['what'], cite['quote']))
            elif cite['kind'] == 'owner_report':
                lines.append('  - 所有者报告 `%s`（%s）：%s' % (
                    cite['locator'], cite['what'], cite['quote']))
            elif cite['kind'] == 'client_encyclopedia':
                lines.append('  - 客户端百科 `%s`（%s）：%s' % (
                    cite['locator'], cite['what'], cite['quote']))
            else:
                lines.append('  - 官方 URL <%s>（%s）：%s' % (
                    cite['source'], cite['what'], cite['quote']))
        lines.append('')
    lines += ['## 历史联网尝试（本次没有重新执行这些请求）', '']
    for attempt in report['historical_web_attempts']:
        lines.append('- `%s` → %s' % (attempt['url'], attempt['result']))
    lines += ['', '本报告仅复核归档来源；历史 fetch 失败不是本轮重新探测的结果。'
                  '本轮新增官方材料核查另见任务记录。', '',
              '## “有意拒绝（等客户端依据）”现场读数', '',
              '`%s`' % json.dumps(report['intentional_refusals'], ensure_ascii=False), '',
              '## 自检', '', '`%s`' % json.dumps(report['self_checks'], ensure_ascii=False), '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-dir', default='artifacts/sim/item0030-20261007/assumptions')
    args = parser.parse_args()
    folder = (ROOT / args.output_dir).resolve()
    if not folder.is_relative_to((ROOT / 'artifacts/sim').resolve()):
        parser.error('输出必须在artifacts/sim内')
    report = build()
    if not all(report['self_checks'].values()):
        print('自检失败：', json.dumps(report['self_checks'], ensure_ascii=False))
        return 1
    out_json, out_md = folder / 'assumption-evidence.json', folder / 'assumption-evidence.md'
    if out_json.exists() or out_md.exists():
        print('拒绝覆盖既有证据；使用新的 --output-dir')
        return 2
    folder.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    out_md.write_text(render_md(report), encoding='utf-8')
    print('已写', out_md.relative_to(ROOT), '与', out_json.relative_to(ROOT))
    for entry in report['assumptions']:
        print('  %-4s %-6s %s' % (entry['id'], entry['verdict'],
                                  entry['assumption'][:44]))
    print('汇总：', json.dumps(report['summary'], ensure_ascii=False))
    print('自检：', json.dumps(report['self_checks'], ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
