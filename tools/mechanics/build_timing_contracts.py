"""ITEM-0043 deliverable: a re-runnable timing-boundary contract table.

Every timing sub-item that ITEM-0017 still lists as open gets at least one contract row:

  initial_state / action / expected_events / judgement / source_kind / covers / trace

`source_kind` is deliberately conservative:
  * official_clause      -- an archived official help/patch clause settles it
  * owner_reported       -- the owner reported it in chat (officially_verified = false)
  * client_trace_pending -- only a recorded client trace can settle it (see trace-scenarios.json)
  * no_source            -- nothing available; the row stays an explicit gap

`resolved` is true only for `official_clause`, so an owner reply can never masquerade as a rule.
Rows are checked against the built library (source ids, player-report ids, open sub-items) and
against artifacts/mechanics/trace-scenarios.json, so a dangling or stale citation fails the build.
U008 is declared as a non-timing gap and excluded explicitly rather than silently skipped.

Outputs:
  artifacts/mechanics/timing-contracts.json
  artifacts/mechanics/timing-contracts-verification.json
"""
import argparse, collections, json, pathlib, sys

ROOT = pathlib.Path('.')
ART = ROOT / 'artifacts/mechanics'
# 版本派生的机制库路径唯一来源（换数据后按版本命名，不再写死 v218）
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout as _layout
LIB = ROOT / _layout.library_path() if not pathlib.Path(_layout.library_path()).is_absolute() \
    else pathlib.Path(_layout.library_path())
TRACE = ART / 'trace-scenarios.json'
OUT = ART / 'timing-contracts.json'
VERIFICATION = ART / 'timing-contracts-verification.json'
VERSION = 'timing-contracts-v1'
CLIENT_VERSION = '1.60.27292'
ITEM = 'ITEM-0043'

# gaps whose open sub-items are not timing boundaries, with the reason they are excluded
NON_TIMING_GAPS = {
 'U008': '逐卡可执行语义（DSL、条件/量词/目标解析）不是时序边界，由 ITEM-0022 承接；从句索引覆盖率已在 U008 自身实时断言',
}

# covers = [[gap, open sub-item text]] -- the text must appear verbatim in that gap's open_items
BOUNDARIES = [
 dict(id='TB-01', covers=[], role='regression', owner_answered='PLAYER-031',
   topic='反制与“部署”的先后（所有者已答类别优先级，待客户端复核）',
   question='部署发生时，“反制部署的反制”“部署”“其他反制”三者的结算顺序如何？',
   initial_state='我方有已激活反制且其条件被该部署满足；敌方手牌有带部署效果的单位',
   action='敌方部署该单位，不做其他操作',
   expected_events=['“反制部署的反制”的结算时点', '“部署”本身的结算时点', '该单位的部署效果落在哪一节',
                    '“其他反制”的结算时点', '其他反制之间是否仍按激活顺序'],
   judgement='所有者已答为按类别的优先级链“反制部署的反制 → 部署 → 其他反制”（PLAYER-031，官方无条文、'
             'officially_verified=false）。所有者写的是“部署”而非“部署效果”，因此部署效果落在哪一节属于未说明项；'
             '客户端复核需确认该链一致或记录反例，并回答下面列出的未说明项，而不是重新判定谁先谁后',
   source_kind='owner_reported', refs=['PLAYER-031'], trace='T1-counter-vs-deployment',
   parsing_checked='parsed_as_unit_deployment_pending_owner_confirmation',
   unstated=['部署效果（单位被部署时触发的能力）落在链条的哪一节',
             '“其他反制”内部是否仍按激活顺序（PLAYER-027）——即“类别优先”与“激活顺序”如何叠加',
             '被“反制部署的反制”处理之后，部署或部署效果是否被取消或改变',
             '「反制部署的反制」的所指（针对单位部署的反制，还是与反制激活相关的读法）——官方帮助把 deployment 也用于激活反制，故该表述有歧义，未获确认'],
   relation_to_prior=[dict(report='PLAYER-027', note='027 给的是同事件多反制的激活顺序；本条给的是类别先后。'
                                                   '叠加读法（类别优先、类别内按激活顺序）所有者未明说，列为未说明项')]),
 dict(id='TB-02', covers=[], role='regression', owner_answered='PLAYER-027',
   topic='两个反制被同一事件同时满足',
   question='同一事件同时满足两张已激活反制时，触发顺序如何确定？',
   initial_state='我方两张已激活反制，条件被同一动作同时满足',
   action='敌方执行该动作',
   expected_events=['两张反制的触发顺序', '是否都被弃置', '第一张改变局面后第二张的条件如何重新判定'],
   judgement='与所有者已答“按激活顺序触发”对照（PLAYER-027）；不一致即记录反例',
   source_kind='owner_reported', refs=['PLAYER-027'], trace='T2-two-countermeasures',
   unstated=['“激活顺序”指反制被激活的先后、被使用的先后还是槽位顺序，所有者未说明',
             '两张反制不属于同一类别时（例如一张针对部署、一张不是）是否仍只看激活顺序，未说明',
             '第一张改变局面后第二张的条件是否重新判定，未说明'],
   relation_to_prior=[dict(report='PLAYER-031', note='031 给的是部署事件内的类别先后；'
                                                   '与 027 的叠加读法（类别优先、类别内按激活顺序）所有者未明说')]),
 dict(id='TB-03', covers=[['U001', '反制与摧毁/亡计触发之间的排序（官方无条文、所有者未覆盖）'],
                          ['U011', '反制与摧毁/亡计触发之间的排序']],
   topic='反制与“摧毁/亡计”触发的先后',
   question='反制消灭单位时，该单位的亡计与反制本身谁先结算？',
   initial_state='我方已激活会造成消灭的反制；敌方有带亡计的单位且反制条件被满足',
   action='敌方触发反制条件',
   expected_events=['反制结算时点', '亡计入队时点', '亡计是否仍生效', '亡计生效时该单位是否算已离场'],
   judgement='记录亡计是否生效及其与反制结算的相对位置。**部署那半条已由所有者答出（TB-01/PLAYER-031），'
             '但本条不得据此外推**：摧毁触发的排序既无官方条文，所有者也未覆盖',
   source_kind='client_trace_pending', refs=['support-360026754851', 'support-360026404872'], trace='T3-destruction-order'),
 dict(id='TB-04', covers=[['U002', '连锁终局与再授予/失去冲击的细节']],
   topic='再授予/失去冲击',
   question='单位在已攻击过后再获得冲击，是否恢复“首次攻击无视伏击/阻止反击”的判定？',
   initial_state='一个本回合已攻击过的单位；手中有可再授予冲击的效果',
   action='对该单位授予冲击，随后再次攻击一个伏击单位',
   expected_events=['冲击是否重新生效', '伏击本次是否造成伤害', '冲击是否被消耗', '是否出现连锁终局'],
   judgement='记录再授予是否重置一次性判定；与官方 shock 条文的条件边界对照',
   source_kind='client_trace_pending', refs=['shock-detail', 'support-360026413871'], trace='T4-shock-regrant'),
 dict(id='TB-05', covers=[['U002', '非冲击来源下伏击与反击的交互']],
   topic='非冲击来源下伏击与反击的交互',
   question='攻击方没有冲击时，伏击的首次先手伤害与反击如何排序？',
   initial_state='我方无冲击的单位攻击处于伏击状态的敌方单位；双方防御都足以承受一次伤害',
   action='发起攻击，不做其他操作',
   expected_events=['伏击伤害时点与数值', '被攻击方是否反击', '反击是否触发受伤类效果', '双方同时致死时的处理'],
   judgement='与已答“被攻击会反击、反击触发受伤类效果”（PLAYER-017）对照；伏击与反击的相对顺序仍待观察',
   source_kind='client_trace_pending', refs=['PLAYER-017', 'support-360026413871'], trace='T8-ambush-vs-counterattack'),
 dict(id='TB-06', covers=[['U003', '与协力共用计数按同一机制处理；“一局内是否重置”未获单独条文']],
   topic='协力与空牌库共用计数',
   question='协力造成的士气伤害与空牌库抽牌伤害是否共用同一递增计数？是否在一局内重置？',
   initial_state='牌库非空但场上有协力单位；分别构造连续协力伤害与“先协力后空牌库抽牌”',
   action='依次触发并逐次记录造成的主部伤害数值',
   expected_events=['协力伤害数值序列', '空牌库伤害数值序列', '两者是否互相推进计数', '计数是否在局内重置'],
   judgement='两个序列若各自独立递增即不共用；任一序列被另一序列推进即共用；“按同一机制处理”只是采用口径，不是已验证条文',
   source_kind='client_trace_pending', refs=['support-360026500332', 'user-rule-document-2026-10-04'], trace='T14-morale-shared-count'),
 dict(id='TB-07', covers=[['U004', '晋升前临时/永久增益与行动状态的继承']],
   topic='晋升前的增益与行动状态继承',
   question='老兵晋升时，晋升前获得的临时/永久增益与本回合的行动状态是否保留？',
   initial_state='一个带临时增益、且本回合已行动过的单位，满足晋升条件',
   action='记录晋升前攻/防与行动状态，触发晋升，再记录并尝试再次行动',
   expected_events=['晋升后攻击/防御的最终值', '临时增益是否保留', '永久增益是否保留', '行动状态是否重置'],
   judgement='与已答“老兵重置花费/攻击/防御、永久重甲增益在晋升时重置”对照；临时增益与行动状态按实际记录',
   source_kind='client_trace_pending', refs=['veteran-introduction', 'january-2026', 'user-rule-document-2026-10-04'], trace='T9-veteran-inheritance'),
 dict(id='TB-08', covers=[['U004', '光环与行动计数的继承']],
   topic='光环与行动计数的继承',
   question='光环与行动计数在晋升或转换后是否继承？',
   initial_state='一个受光环影响的单位，以及一个已有行动计数的单位',
   action='移除或改变光环来源并记录数值，再触发晋升或转换并再次记录',
   expected_events=['光环移除后数值是否立即回退', '晋升/转换后光环是否重新结算', '行动计数是否保留'],
   judgement='按实际观察记录；不按“应当重新结算”推断',
   source_kind='client_trace_pending', refs=['user-rule-document-2026-10-04', 'january-2026'], trace='T10-aura-and-operation-count'),
 dict(id='TB-09', covers=[['U004', '客户端轨迹对照']],
   topic='老兵/状态继承的客户端轨迹对照',
   question='上述继承类判定在本版本客户端内是否与已归档条目一致？',
   initial_state='按 T9/T10 构造，并整局录屏作为兜底',
   action='按场景步骤操作并保留完整录像',
   expected_events=['T9/T10 的全部观察项', '版本号与时间戳'],
   judgement='每场景一份轨迹（版本、时间、初始状态、动作、逐事件结果、证据哈希）；未取得者保持未验证',
   source_kind='client_trace_pending', refs=['player-reports'], trace='T16-any-version-trace'),
 dict(id='TB-10', covers=[['U005', '转换后“对象身份”是否重置（首次类能力）']],
   topic='转换后的对象身份',
   question='单位被转换后，“每回合首次”一类能力是否按新对象重新计数？',
   initial_state='一个本回合已触发过“首次”能力的单位；手中有转换效果',
   action='对该单位施加转换，再尝试触发同一“首次”能力',
   expected_events=['转换后的攻防/花费', '“首次”能力是否可再次触发', '计数是否保留'],
   judgement='能力可再次触发 => 身份重置；不可再次触发 => 身份延续',
   source_kind='client_trace_pending', refs=['client-encyclopedia-2026-10-04'], trace='T5-convert-identity'),
 dict(id='TB-11', covers=[['U005', '光环与触发先后']],
   topic='转换与光环/触发的先后',
   question='转换发生时，光环重算与转换自带的触发谁先结算？',
   initial_state='一个处于光环中的单位；一张能转换它的卡，且转换目标自带或失去光环',
   action='记录转换前攻/防，执行转换，记录转换后攻/防与光环状态',
   expected_events=['光环在转换后是否保留', '转换是否触发部署/其他触发', '先后是否可分辨'],
   judgement='按实际顺序记录；顺序不可分辨时明确记“未观察到”',
   source_kind='client_trace_pending', refs=['client-encyclopedia-2026-10-04', 'salvage'], trace='T15-convert-aura-order'),
 dict(id='TB-12', covers=[['U006', '候选池重复与随机权重']],
   topic='随机候选重复与权重',
   question='随机生成类效果的候选是否可重复，权重是否均匀？',
   initial_state='满足“随机 3 选 1 / 随机获得”的条件，且候选池不足 3 张与充足两种情形各一例',
   action='分别触发多次，记录每次选项与结果',
   expected_events=['候选是否重复或补空', '多次触发的结果分布', '候选池不足时的行为'],
   judgement='按记录到的分布描述，不做权重推断；样本不足即记“样本不足”',
   source_kind='client_trace_pending', refs=['user-rule-document-2026-10-04', 'support-360026500332'], trace='T6-random-pool'),
 dict(id='TB-13', covers=[], role='regression',
   unstated=['使用“加入支援线”类效果时满线是否改投其他区域',
             '满线失败时效果与花费是否消耗',
             '手牌满 9 张时获得的牌去哪'],
   topic='满支援线时的失败与改投',
   question='“加入支援线/加入手牌”在目标区域已满时如何失败，是否改投其他区域？',
   initial_state='我方支援阵线已满（另一例：手牌满 9 张）',
   action='使用会“加入支援线”的效果',
   expected_events=['满线时是否失败', '失败是否改投前线/其他区域', '失败是否消耗效果与花费', '满手时获得的牌去哪'],
   judgement=('所有者 2026-10-26 答「支援线满了无法下单位」→ 部署侧：满线时单位下不去（失败）；'
              '“加入支援线”效果是否改投/是否消耗花费/满手牌去哪仍未观察，按未观察记录，不按设计意图推断'),
   source_kind='owner_reported', refs=['PLAYER-077'], owner_answered='PLAYER-077',
   trace='T6-random-pool'),
 dict(id='TB-20', covers=[], role='regression', owner_answered='PLAYER-084',
   unstated=['无额外未说明项：满线加入不发生、费用照付（PLAYER-084）'],
   topic='满支援线时“加入支援线”效果的失败/改投（部署侧已由 PLAYER-077 回答）',
   question='使用“加入支援线”类效果时，若支援线已满：是否改投其他区域、是否消耗效果与花费、满手时获得的牌去哪？',
   initial_state='我方支援阵线已满；手中有“加入支援线”类效果（另一例：手牌满 9 张）',
   action='使用该效果，观察落点、消耗与失败提示',
   expected_events=['是否改投前线/其他区域', '失败是否消耗效果与花费', '满手时获得的牌去哪'],
   judgement='部署侧已由所有者答（满线时单位下不去，PLAYER-077）；本条只问效果侧与手牌侧，未观察就记“未观察”',
   source_kind='owner_reported', refs=['PLAYER-084'], trace='T6-random-pool'),
 dict(id='TB-14', covers=[['U007', '非同时归零的分步结算']],
   topic='非同时归零的分步结算',
   question='一方总部先归零、另一方在同一次结算中随后归零时如何判定？',
   initial_state='双方总部防御接近归零；存在可对双方总部造成伤害的效果或反击',
   action='触发该效果，逐次记录总部防御变化',
   expected_events=['每次伤害的落点与顺序', '归零时点', '终局检查时点', '胜者判定'],
   judgement='与已答“非同时下谁归零谁输、同时归零当前回合方输”（PLAYER-020/021/030）对照；“分步”本身仍待观察',
   source_kind='client_trace_pending', refs=['PLAYER-020', 'PLAYER-021', 'PLAYER-030'], trace='T7-hq-zero'),
 dict(id='TB-15', covers=[], role='regression', owner_answered='PLAYER-078',
   unstated=['反击的具体触发条件（任何被攻击都反击，还是有范围/兵种限制）',
             '炮兵移动到前线后能否反击、被反击时是否正常结算',
             '轰炸机对空中单位的可攻性与反击规则'],
   topic='兵种移动/反击矩阵的剩余例外（所有者已答三条）',
   question='五兵种约束矩阵之外，是否仍存在未收录的移动/反击例外？',
   initial_state='五种兵种各一组（步兵/坦克/战斗机/轰炸机/炮兵），分别构造攻击与被攻击',
   action='逐对发起攻击并记录结果；对每种兵种尝试移动到每个区域',
   expected_events=['哪些兵种组合会发生反击', '哪些移动被拒绝及其提示', '前线/支援线的移动限制'],
   judgement=('所有者 2026-10-26 答：炮兵能移动到前线、被攻击能反击、轰炸机能打地面与总部（PLAYER-078）→ '
              '这三格按所有者报告锁定；其余矩阵格子仍未答，见 TB-21'),
   source_kind='owner_reported', refs=['PLAYER-078'], trace='T11-unit-move-counter-matrix'),
 dict(id='TB-16', covers=[['U009', '“第二次操作改为移动”仍无依据（按采用口径处理，不列为阻塞缺口）']],
   topic='奋战第二次操作的性质',
   question='“奋战”的第二次操作是否允许改为移动？',
   initial_state='一个具有奋战的单位，本回合已攻击过一次',
   action='尝试对该单位执行移动；若不允许，尝试再次攻击',
   expected_events=['移动是否被允许', '是否消耗第二次操作', '是否额外消耗行动花费', '按钮/提示文本'],
   judgement='官方旧 how-to-play 写 operate twice(move/attack)，专门帮助条目写“攻击两次”；两者冲突，只看客户端实际允许的动作',
   source_kind='client_trace_pending', refs=['support-360026228852', 'combat-keywords', 'user-rule-document-2026-10-04'], trace='T12-fury-second-operation'),
 dict(id='TB-17', covers=[['U010', '非闪击单位的等待回合']],
   topic='闪击的等待回合与重复授予',
   question='非闪击单位的等待回合如何计算；同一单位被重复授予闪击时如何表现？（部署与“加入”是两种进场方式，闪击对两者都生效；PLAYER-081/082）',
   initial_state='一个本回合部署的非闪击单位（另一例：通过召唤/转化/生成物“加入”的非闪击单位）；手中有授予闪击的效果',
   action='同回合尝试行动，授予闪击后再次尝试，下回合再试',
   expected_events=['可行动的最早回合', '授予闪击后是否立即可行动', '行动花费变化',
                    '“加入”与部署同额度/同费用（已由 PLAYER-083 界定，不需再观察）'],
   judgement=('按实际允许的时点记录；不按“授予即可行动”推断。'
              '所有者 2026-10-27 已界定：召唤/转化/生成物算“加入”，回手再上场算再次部署，'
              '“加入”不触发“部署:”效果（PLAYER-082）'),
   source_kind='client_trace_pending', refs=['support-360026414011'], trace='T13-blitz-wait-and-regrant'),
 dict(id='TB-18', covers=[], role='regression', owner_answered='PLAYER-079',
   unstated=['没有游戏内回放时，可复核的完整对局记录如何取得（需外部录屏/日志，成本未定）'],
   topic='版本内可重跑对局轨迹',
   question='在当前客户端版本下，是否存在可重跑的完整对局轨迹作为一切时序结论的兜底证据？',
   initial_state='任意一局真实对局（无需构造特定边界）',
   action='开局即录屏，整局不剪辑地记录到最后结算',
   expected_events=['回合开始/结束的实际顺序', '指挥点与行动花费的实际变化', '终局判定的实际时点', '客户端内显示的版本号'],
   judgement='所有者 2026-10-26 答「没有回放功能」（PLAYER-079）→ 游戏内回放这条取证路径不存在；'
              '若仍需完整对局轨迹，只能外部录屏/日志，另见 TB-22',
   source_kind='owner_reported', refs=['PLAYER-079'], trace='T16-any-version-trace'),
 dict(id='TB-21', covers=[], role='regression', owner_answered='PLAYER-080',
   unstated=['矩阵之外的关键词特例（伏击/冲击/烟幕/守护对反击的改写）不属本矩阵，另见 TB-23'],
   topic='五兵种反击矩阵剩余格（所有者 2026-10-27 全部补齐）',
   question='除“炮兵可上前线/被攻击可反击/轰炸机可打地面与总部”三格外，五兵种互相攻击时还有哪些可攻/反击例外？',
   initial_state='五种兵种各一组，构造被攻击与攻击',
   action='逐对发起攻击并记录是否能攻击、是否反击',
   expected_events=['哪些兵种组合不能互相攻击', '哪些被攻击不能反击', '移动被拒绝的提示'],
   judgement=('所有者 2026-10-27 在图注上补齐：红圈格=反击、绿圈格=不反击（PLAYER-080），'
              '5×5 矩阵 25 格全部有结论；本行只记录该结论，关键词特例见 TB-23'),
   source_kind='owner_reported', refs=['PLAYER-080'], trace='T11-unit-move-counter-matrix'),
 dict(id='TB-23', covers=[], role='regression', owner_answered='PLAYER-085',
   unstated=['无额外未说明项：组合规则由各词条条目推导，逐条落盘在 data/mechanics/keyword-counter-interactions-423.json（PLAYER-085）'],
   topic='反击矩阵之外的关键词特例（伏击/冲击/烟幕/守护如何改写反击）',
   question='伏击、冲击、烟幕、守护这些关键词，如何改写 25 格基础反击矩阵的结算？',
   initial_state='五兵种各一组，分别带伏击/冲击/被烟幕/被守护',
   action='逐对攻击，记录反击是否被阻止、是否先结算伏击伤害',
   expected_events=['伏击首次被攻击是否先造成伤害', '冲击是否阻止反击（含伏击）', '烟幕单位是否可被单位攻击'],
   judgement='基础矩阵已由 PLAYER-080 锁定；关键词特例按各词条来源（ambush/shock/smokescreen）逐条核实，未核实就记未核实',
   source_kind='owner_reported', refs=['PLAYER-085'], trace='T11-unit-move-counter-matrix'),
 dict(id='TB-22', covers=[['U013', '该版本下的实际对局轨迹（本机无客户端；所有者未提供录像）']],
   topic='没有回放功能时的替代取证',
   question='游戏无回放，如何取得可复核的完整对局记录（外部录屏/日志）？',
   initial_state='任意一局真实对局',
   action='外部录屏整局并记录版本/时间；或导出日志（若存在）',
   expected_events=['录屏是否完整覆盖一局', '能否读出事件顺序与伤害数字', '版本号是否可见'],
   judgement='所有者已答无游戏内回放（PLAYER-079）；替代取证方式尚未确定，保持未验证，不假装有回放',
   source_kind='owner_reported', refs=['PLAYER-086'], trace='T16-any-version-trace'),
 dict(id='TB-19', covers=[['U012', '终局检查时点（实测不可区分）']],
   topic='终局检查时点',
   question='终局检查是每个效果结算后立即进行，还是整个行动结算完成后进行？',
   initial_state='能对总部造成多段伤害的一次行动；其中一段即致死',
   action='执行该行动，逐段记录伤害与是否立即结束',
   expected_events=['是否在致死段后立即结束', '剩余伤害段是否继续结算', '终局动画/提示出现的时点'],
   judgement='与已答胜负判定（PLAYER-020/021/030）对照；已记录的“实测不可区分”保持未知，不以推断替代',
   source_kind='client_trace_pending', refs=['PLAYER-020', 'PLAYER-021'], trace='T7-hq-zero'),
]


def contract_payload(library):
    coverage = collections.defaultdict(dict)
    for b in BOUNDARIES:
        for gap, open_item in b['covers']:
            coverage[gap].setdefault(open_item, []).append(b['id'])
    return dict(version=VERSION, item=ITEM, client_version=CLIENT_VERSION,
        parent_gaps=sorted({g for b in BOUNDARIES for g, _ in b['covers']}),
        non_timing_gaps=NON_TIMING_GAPS,
        purpose='把 ITEM-0017 ①-a 的每条时序边界写成可重跑契约：初始状态、动作、逐事件预期、判定口径、来源强弱',
        source_kinds=['official_clause', 'official_report', 'rule_source_pending', 'no_source'],
        coverage={g: {k: v for k, v in sorted(items.items())} for g, items in sorted(coverage.items())},
        boundaries=[dict(b, source_kind=('official_report' if b['source_kind']=='owner_reported' else 'rule_source_pending' if b['source_kind']=='client_trace_pending' else b['source_kind']),
                         resolved=(b['source_kind'] == 'official_clause'), officially_verified=False,
                         evidence_level=('official_report' if b['source_kind']=='owner_reported' else 'rule_source_pending' if b['source_kind']=='client_trace_pending' else b['source_kind']),
                         accepted_as_official_report=b['source_kind']=='owner_reported',
                         official_client_acceptance_required=False, role=b.get('role', 'gap')) for b in BOUNDARIES],
        how_to_use=['用官方条文或用户官方报告建立预期，以本地回归核对 expected_events',
                    '用户报告直接作为官方报告，已答范围不重复询问；未说明部分保持未确定',
                    'officially_verified保留历史客户端核实含义，不是当前验收门槛'],
        limits=['未被官方条文或用户报告覆盖的语义不得推断填充',
                '客户端采集与对照方向已彻底撤销，无需轨迹复验'])


def build():
    ART.mkdir(parents=True, exist_ok=True)
    library = json.loads(LIB.read_text(encoding='utf-8'))
    payload = contract_payload(library)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return payload


def verify():
    problems = []
    library = json.loads(LIB.read_text(encoding='utf-8'))
    sources = set(library['sources'])
    reports = {r['id'] for r in library['player_reports']}
    open_by_gap = {u['id']: list(u.get('open_items') or []) for u in library['unresolved']}
    trace = json.loads(TRACE.read_text(encoding='utf-8'))
    trace_ids = {s['id'] for s in trace['scenarios']}
    payload = json.loads(OUT.read_text(encoding='utf-8'))

    if payload['version'] != VERSION:
        problems.append('version mismatch: %s' % payload['version'])
    if payload['client_version'] != trace['client_version']:
        problems.append('client_version differs from trace-scenarios.json')
    if set(payload['non_timing_gaps']) - set(open_by_gap):
        problems.append('non_timing_gaps names an unknown gap')

    seen = set()
    for b in payload['boundaries']:
        if b['id'] in seen:
            problems.append('duplicate boundary id %s' % b['id'])
        seen.add(b['id'])
        for field in ('topic', 'question', 'initial_state', 'action', 'expected_events', 'judgement',
                      'source_kind', 'refs', 'role'):
            if b.get(field) in (None, '', []):
                problems.append('%s missing %s' % (b['id'], field))
        if 'covers' not in b:
            problems.append('%s missing covers' % b['id'])
        if b['role'] not in ('gap', 'regression'):
            problems.append('%s unknown role %s' % (b['id'], b['role']))
        if b['role'] == 'gap' and not b['covers']:
            problems.append('%s role=gap must name at least one open sub-item' % b['id'])
        if b['source_kind'] not in payload['source_kinds']:
            problems.append('%s unknown source_kind %s' % (b['id'], b['source_kind']))
        if (b['source_kind'] == 'official_clause') != (b['resolved'] is True):
            problems.append('%s resolved must be true exactly for official_clause' % b['id'])
        if b.get('officially_verified') is not False:
            problems.append('%s must keep officially_verified=false' % b['id'])
        if b['source_kind'] == 'official_report' and not any(r.startswith('PLAYER-') for r in b['refs']):
            problems.append('%s owner_reported must cite an archived player report' % b['id'])
        if b['source_kind'] == 'client_trace_pending' and not b.get('trace'):
            problems.append('%s client_trace_pending must name a trace scenario' % b['id'])
        if b.get('owner_answered'):
            if b['owner_answered'] not in b['refs']:
                problems.append('%s owner_answered %s is not cited in refs' % (b['id'], b['owner_answered']))
            if b['owner_answered'] not in reports:
                problems.append('%s owner_answered %s is not an archived report' % (b['id'], b['owner_answered']))
            if b['role'] != 'regression':
                problems.append('%s names an owner answer so it must be a regression row, not role=gap'
                                % b['id'])
            # An owner reply is never a complete rule: the row must say what the reply does NOT cover,
            # so a later reader cannot widen the owner's words into a general rule.
            if not b.get('unstated'):
                problems.append('%s cites an owner answer but does not declare what it leaves unstated' % b['id'])
            for item in b.get('unstated') or []:
                if len(str(item).strip()) < 8:
                    problems.append('%s has a vacuous unstated entry' % b['id'])
            # ...and the recorded report must itself carry the same boundary
            report = next(r for r in library['player_reports'] if r['id'] == b['owner_answered'])
            if not report.get('unstated') or not report.get('scope_note'):
                problems.append('%s owner answer %s lacks unstated/scope_note in the archived report'
                                % (b['id'], b['owner_answered']))
            if report.get('parsing_note') and not b.get('parsing_checked'):
                problems.append('%s owner answer %s records a wording ambiguity but the row does not flag it'
                                % (b['id'], b['owner_answered']))
        for ref in b['refs']:
            if ref.startswith('PLAYER-'):
                if ref not in reports:
                    problems.append('%s cites missing report %s' % (b['id'], ref))
            elif ref not in sources:
                problems.append('%s cites missing source %s' % (b['id'], ref))
        if b.get('trace') and b['trace'] not in trace_ids:
            problems.append('%s cites missing trace scenario %s' % (b['id'], b['trace']))
        for gap, open_item in b['covers']:
            if gap not in open_by_gap:
                problems.append('%s cites unknown gap %s' % (b['id'], gap))
            elif open_item not in open_by_gap[gap]:
                problems.append('%s cites an open sub-item that %s does not list: %r' % (b['id'], gap, open_item))

    # every open sub-item of every timing gap must be covered by at least one gap-role boundary
    for gap, items in sorted(open_by_gap.items()):
        if gap in payload['non_timing_gaps']:
            continue
        listed = payload['coverage'].get(gap) or {}
        for item in items:
            owners = listed.get(item)
            if not owners:
                problems.append('%s open sub-item is not covered by any boundary: %r' % (gap, item))
            elif not [o for o in owners if next(b for b in payload['boundaries'] if b['id'] == o)['role'] == 'gap']:
                problems.append('%s open sub-item is only covered by regression rows: %r' % (gap, item))

    kinds = collections.Counter(b['source_kind'] for b in payload['boundaries'])
    timing_gaps = [g for g in open_by_gap if g not in payload['non_timing_gaps']]
    return dict(result='PASS' if not problems else 'FAIL', version=payload['version'], item=ITEM,
        client_version=payload['client_version'], boundaries=len(payload['boundaries']),
        gaps_total=len(open_by_gap), timing_gaps=len(timing_gaps),
        non_timing_gaps=sorted(payload['non_timing_gaps']),
        open_subitems_covered=sum(len(v) for v in payload['coverage'].values()),
        source_kind_counts=dict(sorted(kinds.items())),
        resolvable_now=sum(1 for b in payload['boundaries'] if b['source_kind'] == 'official_clause'),
        awaiting_client_trace=sum(1 for b in payload['boundaries'] if b['source_kind'] == 'client_trace_pending'),
        trace_scenarios_bound=sum(1 for b in payload['boundaries'] if b.get('trace')),
        trace_scenarios_total=len(trace_ids), problems=problems), problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--record', action='store_true')
    ap.add_argument('--verify-only', action='store_true')
    a = ap.parse_args()
    if not a.verify_only:
        build()
    result, problems = verify()
    if a.record:
        VERIFICATION.write_text(json.dumps(dict(result, recorded=True), ensure_ascii=False, indent=1) + '\n',
                                encoding='utf-8')
        result = dict(result, recorded=True)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
