"""Reviewed rule claims. Quoted anchors must exist in saved official documents.
No rule here claims to be a full effect interpreter or authoritative timing engine.
"""
RULES=[]
def rule(id,name,category,statement,source=None,anchor=None,limits='卡牌明确例外优先；未定义的组合结算顺序未知',status='documented'):
    RULES.append(dict(id=id,name=name,category=category,statement=statement,status=status,
        evidence=[] if source is None else [dict(source=source,anchor=anchor)],limits=limits))
rule('hand','手牌','zone','手牌最多9张；溢出抽牌不进入可用手牌。','support-360026500332','up to 9 cards', '溢出是否触发弃牌类效果未核实')
rule('mulligan','起手与换牌','setup','先手起手4张，后手5张；开局允许换牌。','support-360026500332','starts with 4 cards','替换牌是否排除原牌、重洗顺序与后手资源补偿未核实')
rule('fatigue','空牌库与士气伤害','resource','卡组为空时抽牌，总部受到士气伤害：第一次1点，第二次2点，依次递增；士气伤害算作伤害但无法被减少或转移。','support-360026500332','For each subsequent start-of-turn draw','递增计数是否随抽牌来源变化、额外抽牌的递增时点与计数器重置未核实；羁绊与空牌库是否共用计数器未获条文确认', 'partial')
rule('morale_damage','士气伤害（机制命名）','resource','官方把士气伤害称为此前的疲劳伤害（Fatigue Damage）；羁绊（协力）从手牌打出时造成的总部伤害即属于该机制。','morale','previously','官方未说明多张羁绊牌的递增序列、与空牌库计数的关系及重置时点；客户端词条只描述空牌库情形，两者是否共用计数器仍未核实', 'partial')
RULES[-1]['evidence'].append(dict(source='user-rule-document-2026-10-04',anchor='无法被减少或转移'))
RULES[-1]['user_document_evidence']='data/mechanics/用户游戏词条规则-2026-10-04.md（用户提供，版本未知）'
rule('frontline','前线','zone','前线最多5个单位，只有一方控制；支援线向非敌控且未满前线移动。','support-360026464712','five units')
rule('support','支援线','zone','支援线容纳总部及最多4个单位，通常部署单位于支援线。','support-360026757171','four additional units','特殊部署、满区域效果失败/改投区域须逐卡核实')
rule('order','指令','card_type','支付部署费用使用指令，效果依卡牌；被反制不退还费用。','support-360026754851','Kredits','即时/延迟事件具体先后、无效目标处理未知')
rule('countermeasure','反制','card_type','激活反制保留在手牌；下一敌方回合条件满足则生效并弃置，未触发则失活；己方回合主动取消退费用；同一张反制可同时激活多张，各自按自身条件触发（官方补丁具名修复：两张 HIT THE DROP POINT 分别在敌方第一、第二个单位部署时触发）。','support-360026404872','hand','两个反制被同一事件同时满足时按激活顺序触发（所有者本人对局观察 PLAYER-027，客户端1.60.27292）；官方无通用优先级条文，该顺序来自实测；手牌溢出与被弃置反制细节未知')
RULES[-1]['evidence'].append(dict(source='archival-notes',anchor='two HIT THE DROP POINT countermeasures were activated'))
rule('damage','伤害与摧毁','combat','攻击防御及操作费用由卡牌字段决定；防御降至0或以下摧毁。','support-360026768151','defense','伤害分配、触发队列、同时致死/胜负时点未完整核实', 'partial')
rule('infantry','步兵','unit_type','步兵为官方单位类型；一般从支援线攻击敌前线，进入前线后可攻击敌支援线。','support-360026757171','long-range units','不绕过守护；完整移动/攻击次数与例外未核实','partial')
rule('tank','坦克','unit_type','闪击坦克可在部署回合移动并攻击；每次操作支付费用。','support-360026414011','move and attack','非闪击一般移动/攻击次数与例外未完整核实','partial')
rule('fighter','战斗机','unit_type','属于可从支援线攻击敌支援线的远程类型。','support-360026757171','Fighters','兵种反击限制、空地目标矩阵及移动规则未完整核实','partial')
rule('bomber','轰炸机','unit_type','可从支援线攻击敌支援线，并可绕过守护攻击；被攻击时不造成反击伤害。','support-360026238532','bombers','被攻击时的反击边界部分来自所有者报告；与伏击、冲击的交互未完整核实','partial')
rule('artillery','炮兵','unit_type','可从支援线攻击敌支援线，并可绕过守护攻击；被攻击时会反击，但被轰炸机或炮兵攻击时不反击（所有者报告）。','support-360026238532','artillery','反击例外来自所有者本人对局观察 PLAYER-017，客户端 1.60.27292，无对局轨迹；完整类型矩阵与特殊能力未官方核实','partial')
for id,name,src,anchor,statement in [
 ('ambush','伏击','support-360026413871','will not trigger and the attack will be conducted regularly','每轮首次被攻击时先造成伤害；若消灭攻击者则不受其反击。本轮已用过伏击后，同一单位再次被攻击时伏击不触发，按普通攻击结算；要再次使用伏击需等到下一轮。'),
 ('blitz','闪击','support-360026414011','operation','闪击在单位**部署或加入**战场的回合都可行动一次；部署=从手牌打出（触发“部署:”效果），加入=召唤/转化/生成物等进场（不触发“部署:”效果），回手再上场算再次部署（PLAYER-081/082）；仍支付操作费用；坦克移动与攻击区别依类型规则。'),
 ('fury','奋战','support-360026228852','twice','每回合可攻击两次，每次支付操作费用；不等于两次移动。'),
 ('guard','守护','support-360026238532','headquarter can be guarded','保护同线相邻单位及总部，仅轰炸机和炮兵可绕过。'),
 ('heavyArmor','重甲','support-360026532571','orders','减少单位造成的伤害X，不减少指令伤害；忽略重甲的效果例外。'),
 ('smokescreen','烟幕','support-360026341232','Order cards','不能被单位攻击，移动或攻击失去烟幕；仍可受指令伤害。'),
 ('intel','情报','support-27798653639321','random','揭示随机敌方手牌X张；额外情报叠加揭示数量。')]: rule(id,name,'keyword',statement,src,anchor)
# 闪击：所有者 2026-10-27 指出“加入”也生效，不只部署（PLAYER-081）
for _rule in RULES:
    if _rule['id'] == 'blitz':
        _rule['limits'] = ('所有者 2026-10-27 界定：闪击对“加入”也生效（召唤/转化/生成物都算加入），“加入”不触发“部署:”效果；回手再上场属于再次部署（PLAYER-082）。加入与部署在**行动额度、行动费、重复获得闪击的表现上完全相同**，唯一差别是不触发“部署:”效果（PLAYER-083）')
        _rule['player_report_ids'] = ['PLAYER-081', 'PLAYER-082']   # 加入即生效；加入方式范围
rule('enter_battlefield','加入战场（加入≠触发部署效果）','timing',
     '单位以召唤/转化/生成物等方式进入战场视为“加入”：闪击对此生效，且不触发“部署:”类效果；回手再上场属于再次部署，按部署处理。',
     'player-reports','视为不触发',
     '所有者 2026-10-27 口径：加入与部署相同（占额度/付费/重复授予表现同部署），唯一差别是不触发“部署:”效果（PLAYER-082/083）；部署条目仍以 blitz_deploy_mode 为准',
     'owner_reported')
RULES[-1]['player_report_ids'] = ['PLAYER-082']
rule('shock','冲击','keyword','首次攻击阻止敌方反击伤害，包括伏击单位此次造成的伤害；所有者复述确认“冲击可以无视伏击”（PLAYER-028）。','shock-detail','particularly effective against ambush units','冲击单位首次攻击伏击单位时伏击本次完全不生效（官方文章＋客户端词条＋所有者实测 PLAYER-001/028）；失去/重新授予冲击、决斗与触发伤害不据此推断')
rule('veteran','老兵','keyword','满足该单位的指定条件时升级为对应老兵形态；条件及新形态以版本化卡牌字段为准。','veteran-introduction','transforming into upgraded versions by meeting specific requirements','百科及用户词条明确重置花费、攻击力和防御力；本项目按该定义解释为晋升恢复老兵形态防御力并清除既有伤害。官方2026年1月补丁明确永久重甲增益重置；光环、钳击及行动计数不由此推断。定义解释不冒充218客户端实测。','partial')
RULES[-1]['reviewed_interpretation']=dict(defense_reset_clears_damage=True,
    statement='晋升后防御力重置为老兵形态数值，晋升前既有伤害清除。',
    basis='用户词条老兵：升为老兵会重置花费、攻击力和防御力；用户强调该定义后助手纠正过度保留未知的解释。',
    evidence_level='reviewed_definition_interpretation',client_execution_verified=False,
    version_218_sync_verified=False,source_document='data/mechanics/用户游戏词条规则-2026-10-04.md')
RULES[-1]['evidence'].append(dict(source='january-2026',anchor='permanent Heavy Armor buff was not reset'))
INTERACTIONS=[dict(id='I001',mechanisms=['ambush','shock'],status='documented_partial',
    condition='具有冲击的单位首次主动攻击具有伏击的单位',
    statement='防守方伏击不会对本次冲击攻击造成伤害。',
    evidence=[dict(source='shock-detail',anchor='particularly effective against ambush units')],
    limits='冲击单位首次攻击伏击单位时伏击本次完全不生效（官方文章＋客户端词条＋所有者实测 PLAYER-001/028）；不计算再授予/失去冲击、其他先攻来源与完整攻击合法性'),
 dict(id='I002',mechanisms=['order','countermeasure'],status='documented',
    condition='己方发出指令时，对方存在已激活的反制',
    statement='游戏先检查对方已激活的反制；若反制触发，该指令被忽略并弃置，反制执行其效果后弃置。',
    evidence=[dict(source='how-to-play',anchor='check if your opponent has an activated Countermeasure'),
              dict(source='support-360026404872',anchor='perform an action and then it will be discarded')],
    limits='只证实“指令→反制检查→触发/忽略”这一层；反制之间同时满足条件的排序无官方依据（官方补丁只给出两张同名反制各自按序触发的具名修复）；部署事件内的顺序由所有者报告为“针对部署的反制→部署效果→其他反制”（PLAYER-031，官方无条文、officially_verified=false）；反制与摧毁/亡计触发的排序仍未知（U001）'),
 dict(id='I003',mechanisms=['artillery','bomber','damage'],status='player_reported',
    condition='轰炸机或炮兵攻击炮兵；以及被攻击方是否反击',
    statement='被攻击时会反击；例外为轰炸机与炮兵攻击炮兵时该炮兵不反击；反击伤害会触发受到伤害类效果。',
    evidence=[dict(source='player-reports',anchor='被攻击会反击，除轰炸机和炮兵攻击炮兵，是')],
    limits='所有者本人对局观察 PLAYER-017，客户端 1.60.27292，无对局轨迹；官方与客户端条文只写各类型“攻击时”规则，未写被攻击方的反击矩阵')]
# 2026-10-04 sourced pass: the archived official帮助条目 themselves already state several
# rules the earlier catalog had left open. Quoted below with the official anchor.
rule('blitz_deploy_mode','闪击部署回合的行动方式','timing','闪击在**部署回合**生效且仅一次（部署=从手牌打出，触发“部署:”效果）：步兵可“移动或攻击”，坦克可“先移动再攻击”；两者都需支付行动花费。闪击对“加入”进场同样生效，但那是另一种进场方式，见 enter_battlefield（PLAYER-081/082）。','support-360026414011','For tank units, this means they can get deployed and then move and attack','步兵能否在同一部署回合既移动又攻击仍未知；非闪击单位的等待与额外操作次数未核实')
rule('frontline_control','前线控制条件','zone','只有一方能独占前线；敌方单位在前线时必须先摧毁它们才能把己方单位移入前线。','support-360026464712','exclusively occupying the Frontline','空前线进入、双方同时不在前线及撤退时点按其他条目与卡文处理')
rule('hq_ceiling','总部防御上限与增益','zone','数值上限为99；总部防御可被效果提高，构筑说明以“把总部增益到30防御或更多”为组合技前提。','support-360028381072','30 defense or more','99 上限为所有者报告 PLAYER-021，官方与客户端条文未写；与“可增益到30以上”不冲突（30<99）')
rule('countermeasure_deploy_refund','反制的激活与退还','card_type','已激活反制可再次部署到战场：该动作取消激活并把先前支付的指挥点退还。','support-360026404872','charges back the previously paid Kredits','返还后的卡牌身份、再次激活条件及与部署触发的先后未核实')
rule('order_delay','指令的即时与延迟','card_type','指令效果可能是发出后立即生效，也可能延迟稍后生效。','support-360026754851','some Orders have a delay','延迟指令的具体时点、被反制后的费用与目标失效处理未核实')
rule('hq_defense_report','总部初始防御（所有者报告）','zone','总部初始防御为20。','player-reports','总部初始防御20','PLAYER-009/019 均为所有者本人对局观察，客户端版本 1.60.27292（PLAYER-026 截图），无录像/对局轨迹；官方帮助全文与检索未给出该数值；不据此推断胜负判定时点','player_reported')
RULES[-1]['player_report_ids']=['PLAYER-009','PLAYER-010']
# 五兵种的可执行约束矩阵：官方/客户端条文优先，玩家报告单列且不升格。
UNITS={
 'infantry':dict(name='步兵',constraints=['只能攻击相邻战线的敌人','闪击时部署回合可移动或攻击'],
   evidence=[dict(source='client-encyclopedia-2026-10-04',anchor='步兵只能攻击相邻战线的敌人'),
             dict(source='support-360026414011',anchor='they can get deployed, then move or attack during the same turn')],
   limits='进入前线后的目标范围、反击与多目标规则未核实'),
 'tank':dict(name='坦克',constraints=['能在同一回合移动并攻击','闪击坦克部署回合可先移动再攻击'],
   evidence=[dict(source='client-encyclopedia-2026-10-04',anchor='坦克能在同一回合移动并攻击'),
             dict(source='support-360026414011',anchor='deployed and then move and attack')],
   limits='非闪击坦克的等待回合与重复操作未核实'),
 'fighter':dict(name='战斗机',constraints=['可攻击任意阵线目标','可拦截攻击同一阵线友军的轰炸机','不能具有烟幕','只有战斗机对轰炸机造成普通反击伤害'],
   evidence=[dict(source='client-encyclopedia-2026-10-04',anchor='战斗机可以攻击任意阵线的目标')],
   limits='拦截的具体时点与结算顺序未核实；“只有战斗机反击轰炸机”为玩家报告PLAYER-012'),
 'bomber':dict(name='轰炸机',constraints=['攻击非战斗机目标时不受反击伤害','被攻击时也不造成反击伤害','可攻击被守护单位但会被战斗机拦截'],
   evidence=[dict(source='client-encyclopedia-2026-10-04',anchor='轰炸机在攻击除战斗机以外的目标时不会受到反击伤害')],
   limits='被攻击时不反击的边界与战斗机拦截时序未核实'),
 'artillery':dict(name='炮兵',constraints=['攻击时不受反击伤害','可攻击被守护单位'],
   evidence=[dict(source='client-encyclopedia-2026-10-04',anchor='炮兵在攻击时不会受到反击伤害'),
             dict(source='support-360026238532',anchor='artillery')],
   limits='被攻击时是否反击、群体伤害与光环叠加未核实'),
}

rule('units_taxonomy','兵种分类（官方卡池属性）','unit_type','官方218卡池的卡牌类型字段为：步兵527、战斗机141、坦克139、轰炸机95、炮兵57，另有指令636与反制51。','official-card-database','official_type','类型计数来自只读卡池快照，不代表各类型完整战斗规则')
RULES[-1]['evidence']=[]
# 2026-10-04 round 2: clauses newly captured from the official help center via its API.
rule('draw_out_of_turn','非己方回合抽牌','effect','可以在不是自己回合时抽牌（例如 M4A1、AGAINST THE ODDS、33rd RECON、COLONIAL DREAMS、ENEMY SPOTTED、Ki-83 等）；任何时候抽到的牌若手牌已满9张，多出的牌被弃置。','support-900001547843','any further cards will be overdrawn and therefore discarded as per the game rules','“手牌满时被弃置”为官方原文；被弃置是否触发弃牌相关效果仍未核实')
rule('countermeasure_lock','反制被封锁（具名卡）','effect','C6N SAIUN 在场时双方所有反制都不会触发。','support-900001548443','no countermeasures will trigger','具名单卡效果；不影响 U011 的通用排序结论，也不推广到其他封锁类效果')
rule('deployment_suppression','部署效果被取消（具名卡）','effect','PETLYAKOV Pe-2FT 在场时双方部署效果都不触发；EVASIVE ACTION 反制敌方部署效果；CLOSE CALL 反制以友方单位为目标的指令或部署效果。','support-27447562351385','no deployment effects will trigger','具名卡效果；部署触发与反制触发的通用先后无官方条文，仅有所有者报告（PLAYER-031）；摧毁触发一侧仍未知（U001）')
rule('surrender','投降与自动投降','setup','可用“投降”在总部被摧毁前结束对局；系统在长时间无操作时自动投降结束对局。','support-900006729083','end a battle before your HQ is getting destroyed','为对局终止机制；持续滥用属违规，与本项目规则判定无关，不作为胜负结算依据')
rule('deck_composition','卡组与总部编制','setup','卡组由39张牌加1个总部组成共40张；主国至少28张（含总部+27张），盟国最多12张。','support-27800508740249','39 cards and 1 HQ','抽卡/构筑界面说明；构筑合法性以ITEM-0005已核实规则为准')
RULES[-1]['evidence'].append(dict(source='support-360026461872',anchor='minimum of 28 cards'))
rule('start_hand','起手与总部归属','setup','先手起手4张、后手5张；每方支援线始终放置其总部。','support-360026757171','always holds your Headquarter (HQ)','与既有 mulligan 条目互补；本条目只补总部位置')
rule('max_value','数值上限（所有者报告）','combat','花费、行动花费、攻击、防御的数值上限均为99。','player-reports','99为上限','所有者本人对局观察 PLAYER-021，客户端 1.60.27292（client_version），官方与客户端条文未写；与指挥点槽硬上限24、收缴费用至多3等具体条款是不同维度，不互相覆盖','player_reported')
RULES[-1]['player_report_ids']=['PLAYER-021']
rule('simultaneous_destruction','同时致死的结算（所有者报告）','combat','同一条指令同时致死 A、B 时：先完整结算该指令，再同时移除 A、B，最后同时执行二者的亡计；亡计生效时被消灭的单位不算已离场，二者互不影响。','player-reports','同时，生效时不算离场','所有者本人对局观察 PLAYER-013/015/016/029，客户端 1.60.27292：亡计同时结算；仍未知：结算中途是否检查终局、非指令来源（攻击/能力）同时致死是否同序','owner_reported')
RULES[-1]['player_report_ids']=['PLAYER-013','PLAYER-015','PLAYER-016']
rule('hq_zero_rule_non_simultaneous','非同时归零的判定（所有者报告）','combat','不是同时归零时，谁的总部归零谁输，与当前是谁的回合无关。','player-reports','非同时下，谁归零谁输','所有者本人对局观察 PLAYER-030，客户端 1.60.27292；官方与客户端条文未写；与“同时归零时当前回合方输”互补','owner_reported')
RULES[-1]['player_report_ids']=['PLAYER-030']
rule('hq_zero_rule','双方总部同时归零的判定（所有者报告）','combat','双方总部同时归零时，当前回合方输（即另一方获胜）。','player-reports','当前是谁的回合就是谁输','所有者本人对局观察 PLAYER-020/026/030，客户端 1.60.27292：同时归零时当前回合方输（另一方胜），非同时归零时谁归零谁输（与回合无关）；官方帮助全文与检索未写；终局检查时点实测不可区分，不再追问','player_reported')
RULES[-1]['player_report_ids']=['PLAYER-020']
rule('suppress_vs_covert','抑制与隐蔽（官方卡文）','status','抑制可以选中隐蔽单位：HIT THE DROP POINT 官方中文卡文为“敌方单位部署时，将其抑制。可影响隐蔽单位。”；所有者补充：只有这张反制的抑制标注可影响隐蔽，其他抑制不自动可选中隐蔽（PLAYER-089）。','online-pool-anchors','可影响隐蔽单位','该句为单卡卡文；未说明普通指令/反制能否选中隐蔽单位，也不构成通用例外条款；隐蔽“不受指令、反制或单位效果影响”的边界仍以客户端词条为准')
RULES[-1]['official_card_evidence']=dict(card='hit_the_drop_point',title='袭击落点',text='敌方单位部署时，将其抑制。可影响隐蔽单位。',source='artifacts/client/online-cards/online-cards-zh-fd767652a82e.json')
rule('official_online_pool','官方在线卡池（decks.kards.com 后端）','taxonomy','官方在线接口 cards 返回 1646 张卡，字段含 attack/defense/kredits/operationCost/attributes/rarity/set/type 与 12 语言 title/text；本次抓取与本地 v218 快照逐字段完全一致（1646/1646）。','online-pool-anchors','count 1646 cards','在线接口是活库，会随版本变化；一致性只针对本次抓取时点（内容哈希 f9b56861c741）；93 张卡在 12 种语言下均无效果文本')
RULES[-1]['official_card_evidence']=dict(endpoint='https://herokuapi.kards.com/graphql',cards=1646,en_sha256='f9b56861c741',zh_sha256='fd767652a82e',comparison='artifacts/client/offline-vs-online.json')
rule('hq_no_full_repair','总部不存在“完全修复”（所有者报告）','zone','总部没有“完全修复”这一概念；修复是单位效果，总部不适用。','player-reports','总部没有完全修复的概念','所有者本人对局观察 PLAYER-022，客户端 1.60.27292（client_version）；官方与客户端条文未写总部修复；总部防御只能被增益类效果改变，不存在“修复回到某值”的规则','player_reported')
RULES[-1]['player_report_ids']=['PLAYER-022']


rule('combat_keywords','战斗关键词集合','taxonomy','仅伏击、闪击、奋战、守护、重甲、冲击、烟幕属于官方定义的战斗关键词。','combat-keywords','Combat Keywords','重甲不同等级仍为一种关键词；其他能力不算此集合')
rule('bond','羁绊','keyword','从手牌打出羁绊卡时，若本回合开始时没有控制同国单位，总部受士气伤害。','bond','at the start of your turn','按回合开始快照判断；伤害递增计数及中立/流亡国家边界未知')
rule('covert','隐蔽','keyword','单位背面部署，攻击或被攻击揭示；隐蔽时不受普通指令、反制、单位能力影响；**亦不受群体效果影响**（除非卡面特别声明，PLAYER-089）。','covert','unaffected by regular orders','针对隐蔽的明确效果例外；群体伤害及揭示顺序逐卡核实')
rule('develop','研发','choice','指定卡池随机提供3张，选择1张；卡池依来源卡。','covert','choose 1 of 3','抽样是否放回、重复候选与不足3张池未核实')
rule('salvage','缴获','keyword','有缴获的卡牌在己方回合摧毁单位，获得其1/1复制到手牌，部署费用最高3。','salvage-release','maximum cost of 3','费用最低值、满手、多重消灭、复制的临时状态与关键词继承未核实')
rule('suppress','抑制（Suppress）','status','官方网页表述为移除关键词和能力、重置攻防；回手后失去抑制状态。重置攻防不据此解释为修复既有伤害。抑制的触发在使用指令后：“使用指令时”的触发先触发其效果，“指令使用后”的触发先被抑制（PLAYER-088）。','salvage','Suppressed units lose all their keywords','客户端百科截图4明确重置攻击力、最大防御力及行动花费，版本未知；PLAYER-014报告无增益原始3攻5防受2伤后为3攻3防，既有伤害保留。部署费、持续光环、触发先后仍未知，不等同钉住/压制（Pin）。', 'partial')
rule('forecast','天气预报','choice','选Blue Skies/Mist/Gale对应天气池，从随机3个天气候选选1张，在下回合开始加入手牌。','weather','at the start of your next turn','27张衍生天气卡，9 Sunny/9 Rain/9 Storm；抽样与满手处理未核实')
rule('convert','转化','effect','可在场上、手牌或牌库中把卡转为新卡；仅影响当前对局，不修改收藏。','convert',"doesn't affect the cards in your collection",'保留伤害、附加效果、位置、就绪与触发身份须逐卡核实', 'partial')
rule('first_time','首次触发','timing','条件首次满足即消耗首次机会，包括能力卡尚未登场时；不应从登场才开始计数。','timing','regardless of whether the card is already in play','计数作用域依卡文，不能统一假定每回合重置')
rule('once_per_turn','每回合一次','timing','每回合一次与首次发生是不同条件，按卡牌原文保存。','timing','once per turn','控制权改变、重复能力计数身份未知')
rule('alpine','山地','keyword','部署或添加时，按控制的其他山地单位数量获得+1/+1；不是所有存量单位一起增长。','allegiance-decks','pour chaque autre unité Alpine','旧扩展定义；当前例外与光环授予山地时是否重触发未知')
rule('mobilize','动员','keyword','己方回合开始获得+1/+1，受到实际伤害后失去动员但保留既有增益；重甲完全阻止伤害可保留动员。','allegiance-decks','perdent Mobiliser si elles subissent des dégâts','旧机制仍在版本218部分经典卡属性中；其全套现代交互未核实')
rule('kredits','指挥点与指挥点槽','resource','玩家每回合获得1个指挥点槽，直到达到12个；回合开始时指挥点会调整至与指挥点槽相等；指挥点槽最多可拥有24个。图鉴条目另述存在额外指挥点槽，可超过自然的12点上限。','client-encyclopedia-2026-10-04','指挥点槽最多可拥有24个','12为自然上限、24为槽位硬上限，两者含义不同：额外槽位只能由卡牌效果获得，官方词表只描述该自然上限。初始槽数、终局时点与“己方回合双方总部归零判己方输”仍只有玩家报告，见未决U007')
RULES[-1]['evidence'].append(dict(source='user-rule-document-2026-10-04',anchor='指挥点槽最多可拥有 24 个'))
RULES[-1]['evidence'].append(dict(source='vocabulary',anchor='natural 12 Kredit maximum'))
RULES[-1]['user_document_evidence']='data/mechanics/用户游戏词条规则-2026-10-04.md（用户提供，版本未知）'
rule('excess_damage','溢出伤害','combat','溢出伤害是总伤害减去目标单位防御力的部分。','client-encyclopedia-2026-10-04','溢出伤害为总伤害减去目标单位的防御力','仅定义；多目标伤害、同时致死与溢出是否触发其他效果未核实','partial')
rule('pin','钉住','status','被钉住单位不能移动或攻击；**被攻击时仍然可以反击**（PLAYER-087）。','vocabulary',"A pinned unit can't move or attack",'持续时间依卡文；修复、控制权改变与解除时点未知；钉住对其他触发/能力的影响未核实')
# Client encyclopedia (user-supplied, version unknown) supplies a first boundary on
# several card-text-only terms. It is added as evidence next to the text-only status,
# never as an official source, and the v218 synchronization stays unverified.
CLIENT_EXTRA={
 'hq':('游戏胜利条件是摧毁敌方总部','升级、修复与控制权改变对总部的影响未核实'),
 'battlelines':('战场上有三条战线','战线数量为界面定义；区域容量与移动合法性按区域规则','zone','战线'),
 'control':('除非被控制的单位是唯一在前线的单位','光环、增益与计数在控制权变更时的归属未核实','effect'),
 'operate':('可以操作战场上的单位移动或攻击','单位类型对移动/攻击的额外限制、操作次数与结算时序未核实','trigger'),
 'infantry':('步兵只能攻击相邻战线的敌人','进入前线后的例外、反击与多目标规则未核实'),
 'tank':('坦克能在同一回合移动并攻击','非闪击坦克的等待与攻击次数未核实'),
 'fighter':('战斗机可以攻击任意阵线的目标','拦截的具体时点与烟幕例外未核实'),
 'bomber':('轰炸机在攻击除战斗机以外的目标时不会受到反击伤害','被攻击时不反击的边界与战斗机拦截时序未核实'),
 'artillery':('炮兵在攻击时不会受到反击伤害','可攻击被守护单位以外的限制与反击矩阵未核实'),
 'blitz':('闪击单位可以在进入战场的回合行动（移动/攻击）','额外操作次数、重复授予与“加入”方式未核实'),
 'fury':('奋战单位一回合中可以攻击两次','是否允许第二次操作改为移动未核实，见U009'),
 'ambush':('伏击单位每回合首次被攻击时，会首先造成反击伤害','刷新时点、失去与重新获得伏击未核实'),
 'shock':('冲击单位攻击单位后，移除冲击','刷新、重复授予与未攻击单位时的保留未核实'),
 'smokescreen':('守护单位和位于前线的单位不能具有烟幕','转移与失去条件未核实'),
 'covert':('隐蔽单位在发起攻击或被攻击后揭示并失去隐蔽','揭示顺序与群体效果例外未核实'),
 'salvage':('其至多花费3点指挥点','满手、多重消灭与复制临时状态未核实'),
 'suppress':('同时重置其攻击力、最大防御力以及行动花费','部署费、持续光环与触发先后未核实'),
 'convert':('伤害、花费和其他效果都将重置','对象身份、区域与持续效果归属未核实'),
 'pin':('压制会于单位所有者下个回合结束时移除','重复压制与控制权改变时未核实'),
 'heavyArmor':('每个单位最多可拥有3重甲','重甲来源叠加与忽略重甲的例外未核实'),
 'pincer':('直到其中一个单位离场或失去钳击','同时离场、复制与晋升继承未核实'),
 'guard':('与守护单位相邻的非守护单位无法被轰炸机和炮兵以外的单位攻击','相邻判定与总部保护边界未核实'),
 'repair':('防御力上限为基础防御力加上此前获得的增益数值','临时增益、光环与伤害记录未核实；总部无“完全修复”概念（PLAYER-022）'),
 'mobilize':('动员单位回合开始时获得+1+1，受到伤害后会失去动员','完全阻止伤害与失去时点未核实'),
 'fatigue':('士气伤害算作伤害，但无法被减少或转移','羁绊是否共用计数器与递减计数的重置时点未核实'),
 'veteran':('升为老兵会重置花费、攻击力和防御力','客户端版本未知；光环、钳击与行动计数继承未核实'),
}
for id,extra in CLIENT_EXTRA.items():
    name,limits=extra[0],extra[1]
    category=extra[2] if len(extra)>2 else None
    display=extra[3] if len(extra)>3 else id
    existing=next((r for r in RULES if r['id']==id),None)
    if existing is None:
        rule(id,display,category or 'keyword','按版本化卡牌原文及客户端词条查询具体条件和结果；不推导通用结算算法。',status='card_text_only',limits='仅建立检索标签，具体数值、条件、时序与例外须逐卡核实')
        existing=RULES[-1]
    existing['evidence'].append(dict(source='client-encyclopedia-2026-10-04',anchor=name))
    if limits not in existing['limits']: existing['limits']=existing['limits']+'；客户端词条边界：'+limits
    existing['user_document_evidence']='data/mechanics/用户游戏词条规则-2026-10-04.md（用户提供，版本未知；与客户端百科同一组机制）'
for _r in RULES:
    if _r['id']=='repair':
        _r['player_report_ids']=['PLAYER-022']
        if '总部无“完全修复”概念（PLAYER-022）' not in _r['limits']:
            _r['limits']=_r['limits']+'；总部无“完全修复”概念（PLAYER-022）'

# Terms supported by actual versioned card text only; no universal rule inferred.
TERMS=[
 ('alpine','山地','keyword',r'\balpine\b'),('mobilize','动员','keyword',r'\bmobiliz\w*'),
 ('pincer','钳击','keyword',r'\bpincer\b'),('veteran','老兵','keyword',r'\bveteran\b'),
 ('deployment','部署触发','trigger',r'\bdeployment\b'),('destruction','摧毁触发','trigger',r'\bdestruction\b'),
 ('reveal','揭示触发','trigger',r'\breveal\b'),('start_turn','回合开始','trigger',r'(?:start|beginning) of (?:your|the|each|a) turn'),
 ('end_turn','回合结束','trigger',r'end of (?:your|the|each|a) turn'),('attack_trigger','攻击事件','trigger',r'\battack\w*'),
 ('operate','操作事件','trigger',r'\boperat\w*'),('move','移动事件','trigger',r'\bmov\w*'),
 ('draw','抽牌','effect',r'\bdraw\w*'),('discard','弃牌','effect',r'\bdiscard\w*'),
 ('destroy','摧毁','effect',r'\bdestroy\w*'),('remove','移除','effect',r'\bremove\w*'),
 ('retreat','回手或撤退','effect',r'\bretreat\w*|return.*hand'),('pin','钉住（Pin）','status',r'\bpin(?:ned)?\b'),
 ('repair','修复','effect',r'\brepair\w*'),('control','控制权','effect',r'take control'),
 ('copy','复制','effect',r'\bcop(?:y|ies)\b'),('add','添加单位或卡牌','effect',r'\badd\w*'),
 ('shuffle','洗入','effect',r'\bshuffl\w*'),('research','研究链','choice',r'\bresearch\b'),
 ('resistance','抵抗军','theme',r'\bresistance\b'),('fight','决斗','effect',r'\bfight\b'),
 ('immune','伤害免疫','status',r'\bimmune\b'),('buff','攻防调整','effect',r'[+-]\d'),
 ('kredits','资源与槽位','resource',r'\bkredit\w*'),('adjacent','相邻位置','selector',r'\badjacent\b'),
 ('random','随机选择','selector',r'\brandom\w*'),('target','目标选择','selector',r'\btarget\w*'),
 ('navy','海军主题','theme',r'\bnavy\b'),('ground','地面单位','selector',r'\bground\b'),
 ('turn_history','前回合历史','timing',r'last turn|previous turn'),('duration','持续时间','timing',r'this turn|next turn'),
 ('cost_change','费用变化','effect',r'cost\w*.*(?:less|more|[+-]\d)'),('hq','总部','zone',r'\bHQ\b')]
for id,name,cat,pattern in TERMS:
    if not any(r['id']==id for r in RULES):
        rule(id,name,cat,'按版本化卡牌原文查询具体条件和结果；不推导通用结算算法。',status='card_text_only',limits='仅建立检索标签，具体数值、条件、时序与例外须逐卡核实')
PATTERNS={id:pattern for id,_,_,pattern in TERMS}
for r in RULES:
    PATTERNS.setdefault(r['id'],r'\b'+r['id']+r'\b')
UNRESOLVED=[
 dict(id='U001',topic='多事件同时触发',reason='已答：指令→检查已激活反制→触发则忽略弃置（官方）；同一张反制可多张激活并各自按条件触发（官方补丁具名修复）；两个反制被同一事件同时满足时按激活顺序触发（所有者实测 PLAYER-027）；部署事件内的顺序为“针对部署的反制→部署效果→其他反制”（所有者实测 PLAYER-031）。仍未知：反制与摧毁/亡计触发的排序（不得据部署那半条外推）',mechanisms=['destruction', 'deployment', 'countermeasure', 'reveal'],
      answered=['指令→检查已激活反制→触发则忽略弃置（官方how-to-play＋反制帮助）', '同一张反制可多张激活、各自按条件触发（官方补丁具名修复，archival-notes）', '两个反制被同一事件同时满足时按激活顺序触发（PLAYER-027）', '部署发生时的结算链：反制部署的反制→部署→其他反制，按反制类别分先后（PLAYER-031）；中间“部署”指部署效果是否触发（PLAYER-032）','反制→亡计→其他触发依次结算（PLAYER-033；PLAYER-062：按激活顺序先反制、再该单位亡计、随后其他死亡观察者；PLAYER-056 同理）'],open_items=['反制与摧毁/亡计触发之间的排序（官方无条文、所有者未覆盖）'],evidence=['support-360026754851', 'support-360026404872', 'archival-notes', 'player-reports']),
 dict(id='U002',topic='先攻、冲击、伤害与致死顺序',reason='已答：冲击单位首次攻击伏击单位时伏击本次不造成伤害（官方帮助＋客户端词条＋所有者实测PLAYER-001），故不存在“两者争先后”的情形；同时被消灭者亡计同时生效且生效时不算离场、同时致死互不影响、反击触发受伤类效果（PLAYER-015/016/017）。仍未知：再授予/失去冲击的细节、非冲击来源下伏击与反击的交互',mechanisms=['ambush', 'shock', 'damage'],
      answered=['伏击每轮首次先伤害、用过即按普通攻击结算（官方ambush帮助）', '冲击首次攻击阻止伏击伤害／冲击无视伏击（官方shock文章＋客户端词条＋PLAYER-001/028）', '同时致死双方都进消灭流程且互不影响（PLAYER-016）'],open_items=['连锁终局与再授予/失去冲击的细节', '非冲击来源下伏击与反击的交互'],evidence=['support-360026413871', 'shock-detail', 'client-encyclopedia-2026-10-04', 'player-reports']),
 dict(id='U003',topic='士气伤害递增',reason='空牌库抽牌递增有官方来源，客户端词条补充士气伤害算作伤害但不可减少或转移；羁绊与空牌库是否共用计数、额外抽牌的递增时点及计数器重置仍未核实',mechanisms=['fatigue', 'bond', 'morale_damage'],
      answered=['空牌库抽牌递增、士气伤害不可减少或转移（官方hands帮助＋所有者词条文档综合5）', '协力造成的也是士气伤害（所有者词条文档能力8）'],open_items=['与协力共用计数按同一机制处理；“一局内是否重置”未获单独条文'],evidence=['support-360026500332', 'user-rule-document-2026-10-04', 'player-reports']),
 dict(id='U004',topic='老兵、钳击与状态继承',reason='老兵重置花费攻防并清除既有伤害按词条定义已采用；钳击、光环与行动计数继承仍未完整核实；定义解释未作版本化客户端执行对照',mechanisms=['veteran', 'pincer', 'alpine', 'mobilize'],
      answered=['老兵重置花费/攻击/防御（所有者词条文档能力23＋官方veteran文章）', '永久重甲增益在晋升时重置（官方2026-01补丁）', '钳击“直到其中一个单位离场或失去钳击”（所有者词条文档能力30＋PLAYER-005/006）'],open_items=['晋升前临时/永久增益与行动状态的继承', '光环与行动计数的继承', '客户端轨迹对照'],evidence=['veteran-introduction', 'january-2026', 'user-rule-document-2026-10-04', 'player-reports']),
 dict(id='U005',topic='变换与状态继承',reason='抑制/转换/隐蔽已由客户端词条记录；所有者已答复制为白板且不保留原有效果、复制体自身效果保留（PLAYER-018）。对象身份（转换后“首次”类能力是否重置）、光环与触发先后仍未核实；总部无“完全修复”概念已由所有者确认（PLAYER-022）',mechanisms=['convert', 'copy', 'repair', 'suppress'],
      answered=['抑制重置攻击力/最大防御力/行动花费（客户端词条＋PLAYER-014）', '转换重置伤害/花费/其他效果（客户端词条）', '复制为白板、不保留原有效果但保留自身效果（PLAYER-018）'],open_items=['转换后“对象身份”是否重置（首次类能力）', '光环与触发先后'],evidence=['salvage', 'client-encyclopedia-2026-10-04', 'player-reports']),
 dict(id='U006',topic='随机卡池与满区域',reason='满手自动弃牌已由官方帮助条目支持；候选重复、随机权重、满支援线的失败/改投与失败触发未完整核实',mechanisms=['develop', 'forecast', 'add', 'hand'],
      answered=['满手9张自动弃牌（官方hands帮助）', '开发为随机3张选1张（所有者词条文档能力15）',
                '满支援阵线时加入：与正常加入相同、唯一区别是不会加入（单位不进战场），花费等照常（PLAYER-084）'],
      open_items=['候选池重复与随机权重'],evidence=['support-360026500332', 'user-rule-document-2026-10-04']),
 dict(id='U007',topic='单位类型、资源与回合完整流程',reason='五兵种约束矩阵已按官方帮助/客户端条文建立并绑定218类型计数（步兵527/战斗机141/坦克139/轰炸机95/炮兵57），指挥点每回合+1至12与槽位硬上限24已入主库；初始总部防御仍只有玩家报告（PLAYER-009为20），回合与终局流程、完整反击矩阵的例外仍未形成当前版本权威合约',mechanisms=['damage', 'kredits', 'operate', 'hq'],
      answered=['五兵种约束矩阵（官方帮助＋客户端词条＋218类型计数）',
                '指挥点每回合+1至12、回合开始调整至槽数、槽位硬上限24（用户词条文档＋客户端词条）',
                '总部初始防御20（PLAYER-009/019）',
                '五兵种反击矩阵 25/25 全部有结论（PLAYER-080）；关键词特例按各词条孤立解释执行（PLAYER-085）',
                '非同时归零谁归零谁输、同时归零当前回合方输、整条嵌套触发链结束后统一判定（PLAYER-020/026/030/040/073）'],
      open_items=['非同时归零的分步结算'],evidence=['support-360026757171', 'vocabulary', 'client-encyclopedia-2026-10-04', 'player-reports']),
 dict(id='U008',topic='逐卡效果语义',reason='从句标签已可从官方双语文本抽取并成为索引，但仍不解析否定、嵌套条件、量词和特殊身份；索引层不等于可执行语义',mechanisms=[],
       answered=['1646张卡原文/属性完整保留（ITEM-0003只读库）',
                 '官方在线接口取到全部1646张卡的双语文本（12语言含zh-Hans）；93张卡在12语言下均无效果文本（非缺翻译，也不得视为无能力）',
                 '逐卡从句索引已建立并挂到全池轴词表（card-clauses-v1）；其实时计数由构建时注入，不在本表硬编码'],
       open_items=['1553张卡的可执行语义（条件/目标/量词/效果/持续/事件/随机/选择）仍需按ITEM-0022的DSL落地',
                   '从句提取器覆盖率的实时断言由构建时注入；未匹配从句不为0即为缺口',
                   '0张卡具备可执行语义；本项只交付索引层，不宣称语义理解完成'],
       evidence=['data/mechanics/card-semantics-v218/', 'artifacts/client/online-cards/', 'u008-per-card-ledger.json']),
 dict(id='U009',topic='奋战来源冲突',reason='官网旧how-to-play仍写operate twice(move/attack)，而专门帮助条目、新战斗关键词概要、客户端词条与闪击条目均写“攻击两次”；两套来源同时保存，是否允许第二次操作改为移动仍未核实',mechanisms=['fury'],
      answered=['采用“攻击两次”口径：官方Fury帮助＋战斗关键词概要＋客户端词条＋所有者词条文档能力12', '旧官网how-to-play的 operate twice 文本保留可查'],open_items=['“第二次操作改为移动”仍无依据（按采用口径处理，不列为阻塞缺口）'],evidence=['support-360026228852', 'combat-keywords', 'user-rule-document-2026-10-04']),
 dict(id='U010',topic='闪击部署回合的行动组合',reason='官方帮助条目已明确步兵“移动或攻击”、坦克“先移动再攻击”；所有者 2026-10-27 另行界定闪击对“加入”也生效（召唤/转化/生成物算加入、加入不触发“部署:”效果、回手再上场算再次部署，PLAYER-081/082）——加入与部署是两种不同进场方式，不互相替代；非闪击单位的等待回合、额外操作次数与重复授予仍未知',
      answered=['步兵部署回合“移动或攻击”、坦克“先移动再攻击”、闪击仅在生效回合一次（官方Blitz帮助）',
           '加入方式：召唤/转化/生成物算加入；回手再上场算再次部署；加入不触发“部署:”效果（PLAYER-082）',
           '加入与部署在行动额度/行动费/重复获得表现上相同，仅不触发部署:效果（PLAYER-083）',
           '非闪击单位需等到部署后的下一回合才能行动；闪击只影响部署回合（官方 how-to-play 中文第 746 行，归档 artifacts/mechanics/sources/how-to-play-zh.txt；R28/PLAYER-036 同口径）'],open_items=['非闪击单位的等待回合'],evidence=['support-360026414011'],
      mechanisms=['blitz_deploy_mode', 'operate', 'blitz']),
 dict(id='U011',topic='指令与反制的结算顺序',reason='“指令→检查已激活反制→触发则忽略并弃置指令”已由官网how-to-play与反制帮助条目证实；两个反制同时满足条件时按激活顺序触发（所有者实测 PLAYER-027）；部署事件内顺序为“针对部署的反制→部署效果→其他反制”（所有者实测 PLAYER-031）。仍未知：反制与摧毁/亡计触发之间的排序',mechanisms=['order_delay', 'countermeasure_deploy_refund', 'countermeasure', 'order'],
      answered=['指令→检查已激活反制→触发则忽略弃置（官网how-to-play＋反制帮助）', '反制部署可退还费用（官方反制帮助）', '指令可延迟生效（官方Orders帮助）', '两个反制同时满足时按激活顺序（PLAYER-027）', '部署发生时的结算链：反制部署的反制→部署→其他反制（按类别优先，PLAYER-031）',
                '反制→亡计→其他触发依次结算（PLAYER-033/062；死亡观察者在其后，PLAYER-056）'],open_items=['反制与摧毁/亡计触发之间的排序'],evidence=['how-to-play', 'support-360026404872', 'support-360026754851', 'player-reports']),
 dict(id='U012',topic='终局与数值上限',reason='所有者本人对局观察（客户端1.60.27292）：总部初始防御20；同时归零时当前回合方输、非同时归零时谁归零谁输（PLAYER-019/020/026/030）；所有数值上限99（PLAYER-021）。官方与客户端条文均未给出，仍缺可重跑对局轨迹；终局检查时点实测不可区分',mechanisms=['hq', 'hq_defense_report', 'hq_ceiling', 'max_value', 'damage'],
      answered=['总部初始防御20（PLAYER-009/019）', '同时归零：当前回合方输即另一方胜（PLAYER-020/026）',
                '非同时归零：谁归零谁输（PLAYER-030）', '所有数值上限99（PLAYER-021）',
                '回放并非验收前提：不要求以游戏回放取证（PLAYER-086）',
                '先结算完整个效果/整条嵌套触发链，再检查终局（PLAYER-040/058/073）'],
      open_items=['终局检查时点（实测不可区分）'],evidence=['player-reports', 'artifacts/mechanics/client-version-2026-10-04/manifest.json']),
 dict(id='U013',topic='逐条时序与客户端对照执行',reason='每条局部规则尚未形成“明确客户端版本＋初始状态＋动作＋逐事件结果”的可重跑轨迹；当前环境无可访问客户端且外网抓取失败（直连超时、系统代理127.0.0.1:7890拒绝连接），只完成来源核对与案例准备',mechanisms=[],
      answered=['已具备明确客户端版本1.60.27292（截图归档＋SHA256）与逐条对照所需字段清单',
                '所有者 2026-10-27：不要求回放/实际对局轨迹（PLAYER-086）'],
      open_items=['该版本下的实际对局轨迹（本机无客户端；所有者未提供录像）'],evidence=['artifacts/mechanics/client-version-2026-10-04/manifest.json']),
]
