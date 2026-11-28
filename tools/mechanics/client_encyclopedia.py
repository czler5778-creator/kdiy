"""User-supplied client encyclopedia captures, distinct from observed matches.

Transcription was visually read from the supplied screenshots. Hash checks verify
the archived bytes, not the truth of the transcription or client version.
"""
import argparse
import hashlib
import json
import shutil
import struct
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/mechanics'

def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

FILES=[
 '7db2a2ba-7f6c-4523-bc16-1b09722e07d4',
 '51687f18-0859-4331-b0dd-aabcc27a8122',
 'b6ddbf3a-222c-4169-92f6-2765812fa8f0',
 'ad124b37-b8f6-43b2-8a57-de27eb9692c6',
 'a3b49978-37de-4d64-a67e-8caa00be58d1',
 'eec4eeb2-4c62-4150-9b8e-2013dbd80212',
 '5fdafc52-d614-41ca-a6e5-ba4e2e6bece0',
]
DIRECTORY=ART/'client-encyclopedia-2026-10-04'
MANIFEST=DIRECTORY/'manifest.json'
# Only fully readable entries. Clipped rows are not transcribed as complete.
TEXT=[
 (1,'wildcards','万能牌','万能牌可用于创建对应稀有度的卡牌。一些万能牌还有国家限制。'),
 (1,'destruction','亡计','亡计效果会在单位被消灭时触发。'),
 (1,'engagement','交战','交战是指一个单位攻击另一个单位，无论是否造成伤害。攻击总部不算交战。'),
 (1,'ambush','伏击','伏击单位每回合首次被攻击时，会首先造成反击伤害。若敌方单位因此被消灭，则其无法对伏击单位造成伤害。'),
 (1,'repair','修复','单位被完全修复时，其防御力增加至防御力上限。防御力上限为基础防御力加上此前获得的增益数值。'),
 (1,'countdown','倒计时','倒计时结束后，此单位将触发一个事件。'),
 (1,'immune','免疫','单位或总部具有免疫时不会受到伤害。'),
 (1,'shock','冲击','冲击单位首次攻击时，被攻击单位不会造成任何反击伤害。冲击单位攻击单位后，移除冲击。'),
 (1,'frontline','前线','前线位于双方支援阵线之间，同一时间只允许一方占领。前线可最多容纳5个单位。'),
 (2,'mobilize','动员','动员单位回合开始时获得+1+1，受到伤害后会失去动员。'),
 (2,'bond','协力','使用该卡牌时，除非回合开始时场上有相同国家的友方单位，否则总部会受到士气伤害。'),
 (2,'deck','卡组构筑','您的卡组必须携带40张牌。若要将卡牌添加到卡组中，请将它们从左侧面板（收藏）拖动到右侧面板（卡组）。'),
 (2,'pin','压制','被压制的单位不能移动或攻击。压制会于单位所有者下个回合结束时移除。'),
 (2,'countermeasure','反制','反制可在手牌激活，敌方无法查看。激活后，敌方回合达成相应条件即可触发记述的效果。'),
 (2,'tank','坦克','坦克能在同一回合移动并攻击。'),
 (2,'fatigue','士气伤害','卡组为空时抽牌，总部会受到士气伤害。第一次1点，第二次2点，以此类推。士气伤害算作伤害，但无法被减少或转移。'),
 (2,'weather','天气','您将在预报后的下个回合获得1张天气牌。天气共有三种类型-晴天、降雨或风暴。每回合只能使用一张天气牌。'),
 (3,'fury','奋战','奋战单位一回合中可以攻击两次。'),
 (3,'guard','守护','与守护单位相邻的非守护单位无法被轰炸机和炮兵以外的单位攻击。'),
 (3,'combat_keywords','对战词条','对战词条为：伏击、闪击、奋战、守护、重甲、冲击和烟幕'),
 (3,'alpine','山地','山地单位部署或加入战场时，每有一个其他友方山地单位，获得一次+1+1。'),
 (3,'develop','开发','从特定卡池中的随机3张牌中选择1张，并将其加入手牌。'),
 (3,'hq','总部','游戏胜利条件是摧毁敌方总部。'),
 (3,'intel','情报','情报牌使用时能显示敌方X张手牌。'),
 (3,'fight','战斗','当两个单位战斗时，对彼此造成等同于其攻击的伤害。这不算作攻击或对战，且无视单位类型规则。'),
 (3,'fighter','战斗机','战斗机可以攻击任意阵线的目标，且能够拦截敌方轰炸机攻击同一阵线的友军。战斗机无法具有烟幕。'),
 (4,'battlelines','战线','战场上有三条战线。双方各有一条支援阵线，分别设有各自总部。支援阵线之间的战线为前线。'),
 (4,'hand','手牌上限','手牌上限为9张。手牌数达到上限后无法增加手牌。'),
 (4,'suppress','抑制','被抑制的卡牌失去所有关键词和效果，同时重置其攻击力、最大防御力以及行动花费。'),
 (4,'draw_trigger','抽取','抽到时向对手展示并触发效果'),
 (4,'order','指令','使用时，一次性触发效果，然后移除。'),
 (4,'kredits','指挥点','玩家每回合获得1个指挥点槽，直到达到12个。回合开始时，指挥点会调整至与指挥点槽相等。指挥点槽最多可拥有24个。'),
 (4,'control','控制','接管控制权后，新控制者可随意使用被控制的单位，直到效果解除。接管控制权时，除非被控制的单位是唯一在前线的单位，否则会移至新控制者的支援阵线。'),
 (4,'retreat','撤退','前线单位撤退时，退回到支援阵线。若支援阵线已满或本就从支援阵线撤退，则返回所有者手牌。'),
 (4,'operate','操作','可以操作战场上的单位移动或攻击。单位的行动需要消耗等同于其行动花费的指挥点。'),
 (5,'support','支援阵线','双方玩家均有其各自的支援阵线。支援阵线可同时容纳四个单位。玩家不能将单位移动至对手的支援阵线。'),
 (5,'salvage','收缴','友方回合，收缴卡牌消灭敌方单位时，将被消灭单位的1/1复制加入手牌，其至多花费3点指挥点。'),
 (5,'infantry','步兵','步兵只能攻击相邻战线的敌人。'),
 (5,'exile','流亡','流亡牌可投入包含本国的卡组，也可投入包含流亡国的卡组。'),
 (5,'excess_damage','溢出伤害','溢出伤害为总伤害减去目标单位的防御力。'),
 (5,'artillery','炮兵','炮兵在攻击时不会受到反击伤害，且能攻击被守护的单位。'),
 (5,'smokescreen','烟幕','烟幕单位无法被敌方单位攻击。单位移动或攻击后将失去烟幕。守护单位和位于前线的单位不能具有烟幕。'),
 (5,'veteran','老兵','此类单位在满足卡面记述的条件后会升为老兵。升为老兵会重置花费、攻击力和防御力。'),
 (5,'passive','被动效果','在场时有特殊效果。'),
 (6,'guarded','被守护','被守护单位只能被轰炸机和炮兵攻击。'),
 (6,'salvaged','被收缴','被收缴单位会与收缴它的卡牌属于同一个国家，属性值为1/1，至多花费3点指挥点。被收缴单位保留原始单位的所有效果。'),
 (6,'trigger','触发','在场时有特殊效果。'),
 (6,'convert','转换','转换会把一张牌换成新的一张卡牌。伤害、花费和其他效果都将重置。'),
 (6,'bomber','轰炸机','轰炸机在攻击除战斗机以外的目标时不会受到反击伤害，但被攻击时也不会造成反击伤害。轰炸机能攻击被守护的单位，但会被战斗机拦截。'),
 (6,'deployment','部署','部署效果会在单位被部署时触发。'),
 (6,'mulligan','重新调度','重新调度发生在对局开始时。在此阶段中，您有一次更换起始卡牌的机会。选择不想要的手牌并点击确认，然后抽取等量的卡牌替换。'),
 (6,'heavyArmor','重甲X','重甲单位交战时，受到的伤害减少X。每个单位最多可拥有3重甲。'),
 (7,'pincer','钳击','部署钳击单位时，可以选择另一个友方单位作为钳击同伴，两者将具有钳击加成，直到其中一个单位离场或失去钳击。'),
 (7,'blitz','闪击','闪击单位可以在进入战场的回合行动（移动/攻击）。'),
 (7,'covert','隐蔽','隐蔽单位入场时背面朝上，揭示前不受指令、反制或单位效果影响且行动花费为1。隐蔽单位在发起攻击或被攻击后揭示并失去隐蔽。'),
 (7,'forecast','预报','预报后，您可选择1张天气牌在下回合获得。选择晴天、降雨或风暴类别，然后选择2k、4k或6k衍生牌。'),
]

def import_captures():
    DIRECTORY.mkdir(parents=True,exist_ok=True);captures=[]
    for index,key in enumerate(FILES,1):
        source=Path('C:/Users/pc/AppData/Local/Temp')/('codex-clipboard-'+key+'.png')
        dest=DIRECTORY/f'image-{index}.png'
        if dest.exists():
            if source.exists(): assert source.read_bytes()==dest.read_bytes(),'Never overwrite a changed capture'
        else: shutil.copyfile(source,dest)
        raw=dest.read_bytes();assert raw[:8]==b'\x89PNG\r\n\x1a\n'
        width,height=struct.unpack('>II',raw[16:24])
        captures.append(dict(id=f'CLIENT-ENC-{index:03}',image=str(dest.relative_to(ROOT)).replace('\\','/'),
            sha256=hashlib.sha256(raw).hexdigest(),width=width,height=height))
    entries=[dict(id='CLIENT-'+mid,mechanisms=[mid],name=name,text=text,capture_id=f'CLIENT-ENC-{index:03}',
        evidence_level='user_supplied_client_encyclopedia',client_version=None,game_version=None,
        version_218_sync_verified=False,observed_match=False,
        limits='Visible encyclopedia definition only. Screenshot version and 218 synchronization unknown; no actual action sequence, timing queue or general exception execution proven.')
        for index,mid,name,text in TEXT]
    write(MANIFEST,dict(schema_version=1,received_date='2026-10-04',capture_date=None,client_version=None,
        captures=captures,entries=entries,transcription='visually transcribed; clipped rows excluded; repeated visible entries deduplicated',
        source='user_supplied_game_encyclopedia_screenshots',official_client_identity_independently_verified=False))
    verify()

def load_entries():
    if not MANIFEST.exists(): return []
    data=json.loads(MANIFEST.read_text(encoding='utf-8'))
    by={c['id']:c for c in data['captures']}
    return [dict(e,image=by[e['capture_id']]['image'],image_sha256=by[e['capture_id']]['sha256']) for e in data['entries']]

def verify():
    data=json.loads(MANIFEST.read_text(encoding='utf-8'))
    assert len(data['captures'])==7
    for c in data['captures']: assert hashlib.sha256((ROOT/c['image']).read_bytes()).hexdigest()==c['sha256']
    assert len({e['id'] for e in data['entries']})==len(TEXT)
    assert all(e['client_version'] is None and not e['observed_match'] and not e['version_218_sync_verified'] for e in data['entries'])
    by={e['mechanisms'][0]:e for e in data['entries']}
    assert '最大防御力以及行动花费' in by['suppress']['text']
    assert '所有者下个回合结束' in by['pin']['text']
    assert '伤害、花费和其他效果都将重置' in by['convert']['text']
    assert '同一个国家' in by['salvaged']['text']
    report=dict(result='PASS',captures=7,entries=len(TEXT),hashes_verified=True,client_version=None,
        version_218_sync_verified=False,match_execution_verified=False,
        scope='Archive integrity and presence of reviewed clauses; automated assertions do not prove transcription accuracy or rule execution.')
    write(ART/'client-encyclopedia-verification.json',report);print(json.dumps(report))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['import','verify']);a=p.parse_args()
    if a.command=='import':import_captures()
    else:verify()
