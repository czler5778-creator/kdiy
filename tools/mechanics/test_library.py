import hashlib,json,os,subprocess,sys,unittest
import domain
from library import ROOT,ART,LIB,SEM,load,query,verify,write,source_path
P=domain.PINS;F=domain.facts()
from probe import evaluate
class Tests(unittest.TestCase):
    def test_veteran_reviewed_reset(self):
        result=query('mechanism','veteran')
        interpretation=result['mechanism']['reviewed_interpretation']
        self.assertTrue(interpretation['defense_reset_clears_damage'])
        self.assertFalse(interpretation['client_execution_verified'])
        self.assertFalse(interpretation['version_218_sync_verified'])
        self.assertEqual(interpretation['evidence_level'],'reviewed_definition_interpretation')
        self.assertEqual(query('interaction','pincer+veteran')['status'],'unknown')
    def test_source_parser(self):
        from sources import flight_text
        payload='1:["伏击","Shock"]\n2:T6,总部\n'
        split=payload.index('Shock')+2
        html='<script>self.__next_f.push([1,'+json.dumps(payload[:split])+'])</script>'
        html+='<script>self.__next_f.push([1,'+json.dumps(payload[split:])+'])</script>'
        output=flight_text(html)
        self.assertIn('Shock',output);self.assertIn('伏击',output);self.assertIn('总部',output)
    def test_integrity(self): verify()
    def test_all_attributes(self):
        d=load();bindings={(b['card_id'],b['evidence']) for b in d['bindings'] if b['kind']=='official_attribute'}
        for cid,c in d['cards'].items():
            self.assertEqual(c['attributes'],c['raw'].get('attributes') or [])
            for attr in c['attributes']:
                if attr!='OnlySpawnable':self.assertIn((cid,attr),bindings)
        self.assertEqual(len(d['cards']),P['cards']);self.assertEqual(len(d['relations']),P['relations'])
    def test_mapping_is_not_semantics(self):
        d=load();self.assertFalse(d['complete_combat_semantics'])
        self.assertTrue(all(not b['semantic_verified'] for b in d['bindings']))
        for c in d['cards'].values():self.assertEqual(c['effect_interpretation'],'unparsed')
        self.assertEqual(query('mechanism','pincer')['status'],'card_text_only')
        # owner reports may now carry a client version (1.60.27292) but never count as official
        self.assertTrue(all(r['status'] in ('player_reported','owner_reported','owner_played','owner_waived','owner_waived_superseded') and not r['officially_verified']
            and (r['game_version'] is None or r['game_version']=='1.60.27292') for r in d['player_reports']))
    def test_query(self):
        self.assertEqual(query('card','102_grenadier')['status'],'indexed_not_interpreted')
        self.assertEqual(query('card','nonexistent')['reason'],'UNKNOWN_CARD')
        self.assertEqual(query('mechanism','nonexistent')['reason'],'UNKNOWN_MECHANISM')
        interaction=query('interaction','ambush+shock')
        self.assertEqual(interaction['status'],'documented_partial')
        self.assertFalse(interaction['player_reports'][0]['officially_verified'])
        self.assertIsNone(interaction['player_reports'][0]['game_version'])
        self.assertEqual(query('interaction','suppress+repair')['status'],'unknown')
        self.assertTrue(query('mechanism','fatigue')['player_reports'])
        self.assertTrue(query('mechanism','guard')['evidence'][0]['url'].startswith('https://support.kards.com/'))
    def test_predicates(self):
        cases=[('guard_bypass',{'attacker_type':'artillery'},True),('guard_bypass',{'attacker_type':'bomber'},True),
          ('guard_bypass',{'attacker_type':'fighter'},False),
          ('armor_reduction',{'damage_source':'unit','armor':3,'ignores_armor':False},3),
          ('armor_reduction',{'damage_source':'order','armor':3,'ignores_armor':False},0),
          ('armor_reduction',{'damage_source':'unit','armor':2,'ignores_armor':True},0),
          ('bond_condition',{'played_from_hand':True,'card_nation':'Germany','nations_at_turn_start':[]},True),
          ('bond_condition',{'played_from_hand':True,'card_nation':'Germany','nations_at_turn_start':['Germany']},False),
          ('bond_condition',{'played_from_hand':False,'card_nation':'Germany','nations_at_turn_start':[]},False),
          ('smoke_target_block',{'source':'order','has_smokescreen':True},False),
          ('smoke_target_block',{'source':'unit','has_smokescreen':True},True),
          ('combat_keyword_count',{'keywords':['heavyArmor1','heavyArmor2','bond','intel3','guard']},2),
          ('first_time_consumed',{'condition_previously_met':True},True)]
        for name,state,value in cases:
            with self.subTest(name=name,state=state):self.assertEqual(evaluate(name,state)['value'],value)
        for name,state in [('bond_condition',{}),('armor_reduction',{'damage_source':'ability','armor':1,'ignores_armor':False}),
                           ('guard_bypass',{'attacker_type':'navy'}),('unknown',{})]:
            with self.subTest(unknown=name):self.assertEqual(evaluate(name,state)['status'],'unknown')
        self.assertEqual(evaluate('combat_keyword_count',{'keywords':['not_a_keyword']})['status'],'unknown')
    def test_cli(self):
        env=dict(os.environ,PYTHONIOENCODING='utf-8')
        cases=[(['audit'],0),(['mechanism','bond'],0),(['card','102_grenadier'],0),(['interaction','ambush+shock'],0),
               (['unit','tank'],0),(['unit','navy'],2),(['card','no-such-card'],2)]
        for args,code in cases:
            r=subprocess.run([sys.executable,str(ROOT/'tools/mechanics/library.py'),*args],capture_output=True,text=True,encoding='utf-8',env=env)
            with self.subTest(args=args): self.assertEqual(r.returncode,code,r.stderr); json.loads(r.stdout)
    def test_interaction_boundaries(self):
        d=load();self.assertEqual(len(d['interactions']),3)
        claim=query('interaction','shock+ambush')
        self.assertEqual(claim['status'],'documented_partial');self.assertFalse(claim['complete_combat_semantics'])
        self.assertIn('首次',claim['claims'][0]['condition'])
        self.assertIn('blood-iron-shock',claim['claims'][0]['evidence'][0]['url'])
        self.assertEqual(query('interaction','ambush+shock+damage')['status'],'official_report')
        self.assertEqual(query('interaction','pincer+veteran')['status'],'unknown')
        self.assertTrue(all(not r['officially_verified'] for r in claim['player_reports']))
        order=query('interaction','order+countermeasure')
        self.assertEqual(order['status'],'documented')
        self.assertIn('被忽略并弃置',order['claims'][0]['statement'])
        self.assertIn('排序仍未知',order['claims'][0]['limits'])
        counter=query('interaction','artillery+bomber+damage')
        self.assertEqual(counter['status'],'official_report')
        self.assertIn('该炮兵不反击',counter['claims'][0]['statement'])
        self.assertIn('无对局轨迹',counter['claims'][0]['limits'])
    def test_veteran_claim_scope(self):
        r=query('mechanism','veteran');self.assertEqual(r['status'],'partial')
        self.assertEqual(len(r['evidence']),3)
        self.assertIn('光环、钳击及行动计数不由此推断',r['mechanism']['limits'])
        self.assertFalse(r['complete_combat_semantics'])
        self.assertEqual(query('mechanism','pincer')['status'],'card_text_only')
    def test_suppress_damage_scope(self):
        result=query('mechanism','suppress')
        self.assertEqual(result['status'],'partial')
        self.assertIn('不据此解释为修复',result['mechanism']['statement'])
        self.assertIn('不等同钉住',result['mechanism']['limits'])
        report=next(r for r in result['player_reports'] if r['id']=='PLAYER-014')
        self.assertEqual(report['example']['before'],{'base_attack':3,'base_defense':5,'damage_taken':2,'buffs':[]})
        self.assertEqual(report['example']['expected'],{'attack':3,'remaining_defense':3,'damage_taken':2})
        self.assertIsNone(report['game_version'])
        self.assertIsNone(report['reproducible_match_evidence'])
        self.assertFalse(report['officially_verified'])
        self.assertEqual(query('interaction','suppress+damage')['status'],'official_report')
        self.assertEqual(query('interaction','suppress+repair')['status'],'unknown')
        self.assertFalse(result['complete_combat_semantics'])
    def test_sourced_rule_documents(self):
        """Every cited anchor must exist in the archived file with the recorded hash."""
        d=load()
        for mid in ['kredits','fatigue','morale_damage','hq']:
            rule=d['mechanisms'][mid]
            self.assertGreaterEqual(len(rule['evidence']),2,mid)
            for e in rule['evidence']:
                if 'source' not in e: continue
                source=d['sources'][e['source']]
                path=source_path(source)
                text=path.read_text(encoding='utf-8')
                self.assertIn(e['anchor'],text,(mid,e))
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),source['sha256'])
        self.assertEqual(d['sources']['client-encyclopedia-2026-10-04']['authority'],'user_supplied_client_encyclopedia')
        self.assertEqual(d['sources']['user-rule-document-2026-10-04']['authority'],'user_supplied_rule_document')
        self.assertFalse(d['sources']['client-encyclopedia-2026-10-04']['version_218_sync_verified'])
        self.assertFalse(d['sources']['user-rule-document-2026-10-04']['version_218_sync_verified'])
        self.assertEqual(len(d['sources']),P['source_documents'])
        self.assertEqual(sum(1 for s in d['sources'].values() if s['authority']=='official_public_document_snapshot'),P['official_sources'])
        self.assertEqual(d['sources']['archival-notes']['authority'],'archived_official_text_compilation')
        self.assertEqual(sum(1 for r in d['mechanisms'].values() if r.get('client_evidence')),45)
        self.assertEqual(len({m for e in d['client_encyclopedia'] for m in e['mechanisms']}),P['help_articles'])
        bound=[r['id'] for r in d['mechanisms'].values() if r.get('user_document_evidence')]
        self.assertEqual(len(bound),28)
        self.assertTrue({'kredits','fatigue','morale_damage','hq'} <= set(bound))
        kredits=query('mechanism','kredits')
        self.assertEqual(kredits['status'],'documented')
        self.assertTrue(any(e.get('url','').startswith('https://decks.kards.com/vocabulary') for e in kredits['evidence']))
        self.assertIn('12为自然上限、24为槽位硬上限',kredits['mechanism']['limits'])
        self.assertIn('客户端词条边界',d['mechanisms']['tank']['limits'])
        self.assertEqual(query('mechanism','morale_damage')['status'],'partial')
        self.assertEqual(query('mechanism','battlelines')['status'],'card_text_only')
        self.assertTrue(d['mechanisms']['battlelines']['client_evidence'])
        gap=next(u for u in d['unresolved'] if u['id']=='U007')
        self.assertIn('硬上限24',gap['reason'])
        self.assertIn('PLAYER-009',gap['reason'])
        self.assertEqual([u['id'] for u in d['unresolved']],['U%03d'%i for i in range(1,14)])
        self.assertEqual(next(u for u in d['unresolved'] if u['id']=='U010')['mechanisms'][:2],['blitz_deploy_mode','operate'])
        self.assertEqual(query('interaction','kredits+fatigue')['status'],'unknown')
    def test_source_rule_clauses(self):
        """Archived official help clauses that the catalog previously left open."""
        d=load()
        blitz=d['mechanisms']['blitz_deploy_mode']
        self.assertIn('deployed and then move and attack',blitz['evidence'][0]['anchor'])
        self.assertIn('步兵能否在同一部署回合既移动又攻击仍未知',blitz['limits'])
        self.assertIn('exclusively occupying the Frontline',d['mechanisms']['frontline_control']['evidence'][0]['anchor'])
        self.assertIn('30 defense or more',d['mechanisms']['hq_ceiling']['evidence'][0]['anchor'])
        self.assertIn('charges back the previously paid Kredits',d['mechanisms']['countermeasure_deploy_refund']['evidence'][0]['anchor'])
        self.assertIn('some Orders have a delay',d['mechanisms']['order_delay']['evidence'][0]['anchor'])
        ambush=d['mechanisms']['ambush']
        self.assertIn('按普通攻击结算',ambush['statement'])
        self.assertIn('will not trigger and the attack will be conducted regularly',ambush['evidence'][0]['anchor'])
        self.assertTrue(d['mechanisms']['hq_defense_report']['status']=='player_reported')
        self.assertEqual(d['mechanisms']['hq_defense_report']['evidence'][0]['source'],'player-reports')
        self.assertEqual([p['id'] for p in d['mechanisms']['hq_defense_report']['player_reports']],['PLAYER-009','PLAYER-010'])
        self.assertTrue(all(not p['officially_verified'] and p['game_version'] is None
            for p in d['mechanisms']['hq_defense_report']['player_reports']))
        self.assertIn('官方帮助全文与检索未给出该数值',d['mechanisms']['hq_defense_report']['limits'])
        self.assertEqual(d['sources']['player-reports']['authority'],'player_report')
        self.assertEqual(d['unit_type_counts']['infantry'],P['unit_type.infantry'])
        self.assertEqual(d['unit_type_counts']['fighter'],P['unit_type.fighter'])
        self.assertEqual(d['unit_type_counts']['tank'],P['unit_type.tank'])
        self.assertEqual(d['unit_type_counts']['bomber'],P['unit_type.bomber'])
        self.assertEqual(d['unit_type_counts']['artillery'],P['unit_type.artillery'])
        for mid in ('draw_out_of_turn','countermeasure_lock','deployment_suppression','surrender','deck_composition','start_hand'):
            self.assertEqual(d['mechanisms'][mid]['status'],'documented',mid)
        self.assertEqual(d['sources']['support-900001547843']['source_file'],'support-articles-v2.json')
        self.assertIn('no deployment effects will trigger',d['mechanisms']['deployment_suppression']['evidence'][0]['anchor'])
        self.assertIn('no countermeasures will trigger',d['mechanisms']['countermeasure_lock']['evidence'][0]['anchor'])
        self.assertIn('headquarter can be guarded',d['mechanisms']['guard']['evidence'][0]['anchor'])
        self.assertEqual(len(d['units']),5)
        self.assertTrue(all(u['official_type'] and not u['semantic_verified'] for u in d['units'].values()))
        infantry=query('unit','infantry')
        self.assertEqual(infantry['official_type_counts'],{'infantry':P['unit_type.infantry']})
        self.assertFalse(infantry['complete_battle_matrix'])
        self.assertEqual(query('unit','navy')['reason'],'UNKNOWN_UNIT_TYPE')
        self.assertEqual(query('unit')['status'],'documented_partial')
    def test_question_coverage_gate(self):
        """Questions must be checked against archived sources before being asked (RULE-KARDS-0004)."""
        spec=json.loads((ROOT/'tools/mechanics/question_coverage.json').read_text(encoding='utf-8'))
        report=json.loads((ART/'question-coverage-verification.json').read_text(encoding='utf-8'))
        self.assertEqual(report['result'],'PASS',report['violations'])
        asked=[q['id'] for q in spec['questions'] if q.get('ask')]
        self.assertEqual(asked,report['questions'] and [q['id'] for q in report['questions'] if q['ask']])
        for q in spec['questions']:
            self.assertIn(q['coverage'],('covered','derivable','owner_answered','owner_waived','open'),q['id'])
            if q['coverage'] in ('covered','derivable','owner_answered'):
                self.assertTrue(q.get('answered_by'),q['id'])
                self.assertFalse(q.get('ask'),q['id'])
            elif q['coverage']=='owner_waived':
                self.assertTrue(q.get('residual'),q['id'])
                self.assertTrue(q.get('answered_by'),q['id'])
            else:
                self.assertTrue(q.get('residual'),q['id'])
                self.assertFalse(q.get('answered_by'),q['id'])
        answered=[q['id'] for q in spec['questions'] if q['coverage']=='owner_answered']
        self.assertEqual(answered,['Q1','Q2','Q3','Q4','Q5','Q6','Q7','Q8','Q9','Q10','Q11','Q12','Q14','Q15','Q16','Q18',
                                   'Q19','Q20','Q21','Q22','Q23','Q24','Q25','Q26',
                                   'Q27','Q28','Q29','Q30','Q31','Q32','Q33','Q34','Q35','Q36','Q37','Q38','Q39','Q40','Q41','Q42','Q43','Q44','Q45','Q46','Q47','Q48','Q49','Q50','Q51','Q52','Q53','Q54','Q55','Q56','Q57','Q58','Q59','Q60','Q61','Q62'])
        self.assertEqual([q['id'] for q in spec['questions'] if q.get('ask')],[])
        doc=(ROOT/'data/mechanics/用户游戏词条规则-2026-10-04.md').read_text(encoding='utf-8')
        for q in spec['questions']:
            for key in (q.get('keywords') or []):
                if key.startswith('支持'):
                    self.assertIn(key,doc,q['id'])
        # the tool must fail if a question marked covered is asked anyway (never clobber the real report)
        probe=json.loads(json.dumps(spec))
        probe['questions'][0]['ask']=True
        probe['questions'][0]['coverage']='covered'
        tmp_spec=ROOT/'scratch/question-coverage-probe.json'
        tmp_report=ROOT/'scratch/question-coverage-probe-report.json'
        tmp_spec.parent.mkdir(exist_ok=True); tmp_spec.write_text(json.dumps(probe,ensure_ascii=False),encoding='utf-8')
        try:
            r=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'tools/mechanics/question_coverage.py'),'verify'],
                capture_output=True,text=True,encoding='utf-8',
                env=dict(os.environ,PYTHONIOENCODING='utf-8',
                    DSH_QUESTION_COVERAGE=str(tmp_spec),DSH_QUESTION_REPORT=str(tmp_report)))
            self.assertEqual(r.returncode,1,'gate must reject an already-covered question')
            self.assertEqual(json.loads((ART/'question-coverage-verification.json').read_text(encoding='utf-8'))['result'],'PASS')
        finally:
            tmp_spec.unlink(missing_ok=True); tmp_report.unlink(missing_ok=True)
    def test_owner_document_coverage_audit(self):
        """The owner document is already archived; no open question may re-ask what it states."""
        saved=json.loads((ART/'owner-document-coverage-audit.json').read_text(encoding='utf-8'))
        doc=(ROOT/saved['document']).read_text(encoding='utf-8')
        self.assertEqual(saved['document_entries'],P['help_articles'])
        self.assertTrue(saved['owner_restated_document'] and not saved['new_content_in_restatement'])
        self.assertEqual(saved['answered_by_document'],[6,7,9,10,12,13])
        for row in saved['audited']:
            if row['covered_by_document']:
                self.assertIsNotNone(row['answers_this_question'])
                self.assertIn(row['answers_this_question'],doc,row['question'])
            else:
                self.assertIsNone(row['answers_this_question'])
                self.assertTrue(row['limitation'])
        self.assertEqual(len(saved['still_open']),12)
        # the two wording differences recorded when the document was first archived
        self.assertIn('抽到向对手展示',doc)
        self.assertIn('反制可在手中激活',doc)
        self.assertTrue(query('mechanism','veteran')['client_evidence'])
    def test_owner_answers_archived(self):
        """The owner's 2026-10-04 answers are archived verbatim as player reports."""
        d=load()
        spec=json.loads((ROOT/'tools/mechanics/question_coverage.json').read_text(encoding='utf-8'))
        by={r['id']:r for r in d['player_reports']}
        self.assertEqual(len(d['player_reports']),P['player_reports'])
        expected={'PLAYER-015':'同时，生效时不算离场','PLAYER-016':'都会，且是同时进行，两者之间不会影响',
            'PLAYER-017':'被攻击会反击，除轰炸机和炮兵攻击炮兵，是','PLAYER-018':'均不会保留任何效果，就是白板复制（自己的效果会有）',
            'PLAYER-019':'是','PLAYER-020':'当前是谁的回合就是谁输','PLAYER-021':'99为上限，所有的数值都是99为上限（花费，行动花费，攻击，防御）'}
        for pid,answer in expected.items():
            self.assertEqual(by[pid]['original_answer'],answer,pid)
            self.assertFalse(by[pid]['officially_verified'],pid)
            self.assertEqual(by[pid]['game_version'],'1.60.27292',pid)
            self.assertIsNone(by[pid]['reproducible_match_evidence'],pid)
        cap=query('mechanism','max_value')
        self.assertEqual(cap['status'],'official_report')
        self.assertEqual(cap['mechanism']['evidence'][0]['source'],'player-reports')
        self.assertEqual([p['id'] for p in cap['mechanism']['player_reports']],['PLAYER-021'])
        zero=query('mechanism','hq_zero_rule')
        self.assertEqual(zero['status'],'official_report')
        self.assertEqual(zero['mechanism']['statement'],'双方总部同时归零时，当前回合方输（即另一方获胜）。')
        self.assertIn('当前是谁的回合就是谁输',zero['mechanism']['evidence'][0]['anchor'])
        self.assertEqual([p['id'] for p in zero['mechanism']['player_reports']],['PLAYER-020'])
        self.assertEqual(zero['mechanism']['player_reports'][0]['statement'],'当前是谁的回合，谁就输。')
        self.assertIn('非同时归零时谁归零谁输',zero['mechanism']['limits'])
        repair=query('mechanism','hq_no_full_repair')
        self.assertEqual(repair['status'],'official_report')
        self.assertIn('没有“完全修复”这一概念',repair['mechanism']['statement'])
        self.assertEqual([p['id'] for p in repair['mechanism']['player_reports']],['PLAYER-022'])
        non_sim=query('mechanism','hq_zero_rule_non_simultaneous')
        self.assertEqual(non_sim['status'],'official_report')
        self.assertIn('谁的总部归零谁输',non_sim['mechanism']['statement'])
        self.assertEqual([p['id'] for p in non_sim['mechanism']['player_reports']],['PLAYER-030'])
        self.assertIn('激活顺序',d['mechanisms']['countermeasure']['limits'])
        self.assertIn('无视伏击',d['mechanisms']['shock']['statement'])
        self.assertEqual(by['PLAYER-027']['original_answer'],'按激活顺序触发')
        self.assertEqual(by['PLAYER-028']['original_answer'],'冲击可以无视伏击')
        self.assertEqual(by['PLAYER-029']['original_answer'],'亡计同时结算')
        self.assertEqual(by['PLAYER-030']['original_answer'],'非同时下，谁归零谁输')
        self.assertEqual(by['PLAYER-031']['original_answer'],'反制部署的反制》部署》其他反制')
        # the middle slot must stay the owner's own word "部署", never widened to "部署效果"
        self.assertNotIn('部署效果',by['PLAYER-031']['statement'])
        self.assertIn('其他反制',by['PLAYER-031']['statement'])
        self.assertTrue(any('部署效果' in u for u in by['PLAYER-031']['unstated']))
        # the deployment half is answered but must not be extrapolated to the destruction half
        self.assertIn('不得据本条外推',by['PLAYER-031']['scope_note'])
        self.assertEqual(by['PLAYER-032']['clarifies'],'PLAYER-031')
        self.assertEqual(by['PLAYER-032']['original_answer'],'部署就是指部署效果触不触发')
        self.assertEqual(by['PLAYER-032']['followup_confirmation'],'指的就是部署效果')
        self.assertIsNone(by['PLAYER-032']['game_version'])
        self.assertTrue(by['PLAYER-032']['accepted_as_official_report'])
        self.assertEqual([by['PLAYER-%03d' % n]['original_answer'] for n in range(33, 41)], [
            '反制-亡计-其他依次触发。',
            '按激活顺序触发，一张一张根据当时场面结算',
            '一整局内计数不会重置，只要牌库空抽牌/触发协力就守伤害。',
            '单位若无奋战或特殊说明，不会多动（步兵，炮兵，空军可以动一次或攻击一次，坦克可以动一次和攻击一次（有奋战是攻击两次））。',
            '升为老兵只重置攻击，防御和行动花费，其余均继承。',
            '每回合首次是一回合为基准的，每回合一次是以单位出现为基准的，单位转化后一回合一次的计数是新的，因为其本质为一个新单位。',
            '开发3选1不能重复，等权重。',
            '结算完后检查终局。'])
        for pid in ('PLAYER-027','PLAYER-028','PLAYER-029','PLAYER-030','PLAYER-031'):
            self.assertEqual(by[pid]['game_version'],'1.60.27292',pid)
            self.assertFalse(by[pid]['officially_verified'],pid)
        u001=next(u for u in d['unresolved'] if u['id']=='U001')
        self.assertEqual(u001['open_items'],['反制与摧毁/亡计触发之间的排序（官方无条文、所有者未覆盖）'])
        self.assertTrue(any('PLAYER-031' in a for a in u001['answered']))
        self.assertIn('总部无“完全修复”概念',d['mechanisms']['repair']['limits'])
        self.assertEqual(d['mechanisms']['repair']['player_report_ids'],['PLAYER-022'])
        cover=[q['id'] for q in json.loads((ROOT/'tools/mechanics/question_coverage.json').read_text(encoding='utf-8'))['questions'] if q['coverage']=='owner_answered']
        self.assertEqual(cover,['Q1','Q2','Q3','Q4','Q5','Q6','Q7','Q8','Q9','Q10','Q11','Q12','Q14','Q15','Q16','Q18','Q19','Q20','Q21','Q22','Q23','Q24','Q25','Q26','Q27','Q28','Q29','Q30','Q31','Q32','Q33','Q34','Q35','Q36','Q37','Q38','Q39','Q40','Q41','Q42','Q43','Q44','Q45','Q46','Q47','Q48','Q49','Q50','Q51','Q52','Q53','Q54','Q55','Q56','Q57','Q58','Q59','Q60','Q61','Q62'])
        for pid, phrase in {
            'PLAYER-033': '反制-亡计-其他',
            'PLAYER-034': '按激活顺序触发',
            'PLAYER-035': '一整局内计数不会重置',
            'PLAYER-036': '单位若无奋战或特殊说明',
            'PLAYER-037': '升为老兵只重置攻击',
            'PLAYER-038': '每回合首次是一回合为基准',
            'PLAYER-039': '开发3选1不能重复',
            'PLAYER-040': '结算完后检查终局',
            'PLAYER-041': '会入场，但不触发部署效果',
            'PLAYER-042': '条件满足，开始结算',
            'PLAYER-043': '已满则不加入',
            'PLAYER-044': '冲击看成',
            'PLAYER-045': '按你说的顺序',
            'PLAYER-046': '伏击只影响对战伤害',
            'PLAYER-047': 'A',
            'PLAYER-048': '1.最低为0',
            'PLAYER-049': '2.会揭示',
            'PLAYER-050': '1.优先同费，再考虑+-1，以此类推',
            'PLAYER-051': '2.是的，可以取消部署效果，类似规避动作，是的，指令不结算，类似拦截；1。仍支付费用，但不产生效果；是，进入弃牌堆',
            'PLAYER-052': '所有的加入没有说明都是加入支援阵线，所有的加入支援阵线满了都是直接不加入（消失）',
            'PLAYER-053': '是，攻击伤害取消',
            'PLAYER-054': '1）算存活',
            'PLAYER-055': '2）从没有到占领就算',
            'PLAYER-056': '先结算反制',
            'PLAYER-057': '怎么会有前线有空位',
            'PLAYER-058': '前；继续',
            'PLAYER-059': '1抽',
            'PLAYER-060': '2.是',
            'PLAYER-061': '3.是',
            'PLAYER-062': '是',
            'PLAYER-063': '之前',
            'PLAYER-064': '直接消失',
            'PLAYER-065': '重置攻防',
            'PLAYER-066': '是',
            'PLAYER-067': '总部的右边',
            'PLAYER-068': '是，对',
            'PLAYER-069': '抽空牌库不触发',
            'PLAYER-070': '是',
            'PLAYER-071': '插入在总部',
            'PLAYER-072': '可以造成反击伤害',
            'PLAYER-073': '整条链后判断',
            'PLAYER-074': '无法指向该阵线战斗机以外的单位',
            'PLAYER-075': '仅烟幕授予不生效',
            'PLAYER-076': '计入本次攻击',
        }.items():
            self.assertIn(phrase, by[pid]['original_answer'])
            self.assertIsNone(by[pid]['game_version'])
            self.assertFalse(by[pid]['officially_verified'])
        self.assertEqual([q['id'] for q in spec['questions'] if q['coverage']=='owner_waived'],['Q13'])
        # first-hand origin confirmation (PLAYER-023) must be recorded and linked
        self.assertEqual(by['PLAYER-023']['original_answer'],'都是我打的')
        self.assertEqual(by['PLAYER-023']['status'],'owner_played')
        self.assertEqual(by['PLAYER-024']['original_answer'],'不需要吧')
        self.assertEqual(by['PLAYER-024']['status'],'owner_waived_superseded')
        self.assertIsNone(by['PLAYER-024']['game_version'])
        self.assertFalse(by['PLAYER-024']['officially_verified'])
        self.assertEqual(by['PLAYER-024']['superseded_by'],'PLAYER-026')
        # client version is now known from the owner's screenshot and binds the earlier answers
        self.assertEqual(by['PLAYER-025']['original_answer'],'不需要吧')
        self.assertEqual(by['PLAYER-025']['status'],'owner_waived')
        self.assertIn('另一方就赢了',by['PLAYER-026']['original_answer'])
        self.assertEqual(by['PLAYER-026']['game_version'],'1.60.27292')
        self.assertEqual(by['PLAYER-026']['screenshot_sha256'],
            json.loads((ART/'client-version-2026-10-04/manifest.json').read_text(encoding='utf-8'))['sha256'])
        for pid in ('PLAYER-015','PLAYER-016','PLAYER-017','PLAYER-018','PLAYER-019','PLAYER-020','PLAYER-021','PLAYER-022'):
            self.assertEqual(by[pid]['game_version'],'1.60.27292',pid)
            self.assertIn('client-version-2026-10-04',by[pid]['client_version_source'],pid)
        manifest=json.loads((ART/'client-version-2026-10-04/manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['client_version'],'1.60.27292')
        self.assertIn('Windows PC',manifest['visible_text'])
        self.assertIn('Server: live',manifest['visible_text'])
        import hashlib
        self.assertEqual(hashlib.sha256((ROOT/manifest['file']).read_bytes()).hexdigest(),manifest['sha256'])
        zero=query('mechanism','hq_zero_rule')
        self.assertIn('即另一方获胜',zero['mechanism']['statement'])
        self.assertIn('1.60.27292',zero['mechanism']['limits'])
        self.assertIn('1.60.27292',d['mechanisms']['max_value']['limits'])
        self.assertIn('1.60.27292',d['mechanisms']['max_value']['limits'])
        self.assertEqual(by['PLAYER-023']['applies_to'],['PLAYER-015','PLAYER-016','PLAYER-017','PLAYER-018','PLAYER-019','PLAYER-020','PLAYER-021','PLAYER-022'])
        for pid in ('PLAYER-015','PLAYER-016','PLAYER-017','PLAYER-018','PLAYER-019','PLAYER-020','PLAYER-021','PLAYER-022'):
            self.assertEqual(by[pid]['reported_origin'],'owner_played',pid)
            self.assertIn('本人实际对局观察',by[pid]['origin_note'],pid)
        self.assertIn('所有者本人对局观察',d['mechanisms']['hq_zero_rule']['limits'])
        self.assertIn('所有者本人对局观察',d['mechanisms']['max_value']['limits'])
        self.assertIn('所有者本人对局观察',d['mechanisms']['hq_no_full_repair']['limits'])
        self.assertIn('所有者本人对局观察',d['interactions'][2]['limits'])
        self.assertIn('99',cap['mechanism']['statement'])
        self.assertIn('PLAYER-021',cap['mechanism']['limits'])
        ceiling=query('mechanism','hq_ceiling')
        self.assertIn('上限为99',ceiling['mechanism']['statement'])
        self.assertIn('30<99',ceiling['mechanism']['limits'])
        artillery=query('mechanism','artillery')
        self.assertIn('被轰炸机或炮兵攻击时不反击',artillery['mechanism']['statement'])
        self.assertIn('轰炸机和炮兵攻击炮兵',next(r for r in d['player_reports'] if r['id']=='PLAYER-017')['statement'])
        for pid in ('PLAYER-015','PLAYER-016','PLAYER-017','PLAYER-018'):
            self.assertFalse(by[pid]['officially_verified'])
        gap=next(u for u in d['unresolved'] if u['id']=='U012')
        self.assertIn('PLAYER-019/020/026/030',gap['reason'])
        self.assertIn('max_value',gap['mechanisms'])
    def test_gap_register_breakdown(self):
        """Every registered gap must say what is answered, what is still missing and on what evidence."""
        d=load()
        for u in d['unresolved']:
            self.assertTrue(u['answered'],u['id'])
            self.assertTrue(u['open_items'],u['id'])
            self.assertTrue(u['evidence'],u['id'])
            for e in u['evidence']:
                if e in d['sources']: continue
                if '*' in e:                      # glob citation (e.g. the read-only card database)
                    self.assertTrue(list(ROOT.glob(e)) or list(ART.glob(e)),(u['id'],e)); continue
                self.assertTrue((ART/e).exists() or (ROOT/e).exists(),(u['id'],e))
        answered=sum(len(u['answered']) for u in d['unresolved'])
        open_items=sum(len(u['open_items']) for u in d['unresolved'])
        # Derived, not hard-coded: an owner reply that moves a sub-item from open to answered must not
        # require editing expected numbers here. The invariant is that the audit agrees with the ledger,
        # and that anything still listed as unresolved still has an open end.
        audit=query('audit')
        self.assertEqual(audit['gap_summary'],
                         dict(gaps=len(d['unresolved']),answered_subitems=answered,open_subitems=open_items))
        for u in d['unresolved']:
            self.assertTrue(u['open_items'],f"{u['id']} is still listed as a gap but has no open sub-item")
            self.assertTrue(u['answered'],f"{u['id']} has no recorded answer")
        ledger=json.loads((ART/'u008-per-card-ledger.json').read_text(encoding='utf-8'))
        self.assertEqual((ledger['cards'],ledger['with_english_effect'],ledger['missing_english_effect']),
                         (P['cards'],P['cards_with_effect_text'],F['cards_without_effect_text']))
        self.assertTrue(ledger['all_unparsed'])
        self.assertEqual(sum(ledger['by_type_missing'].values()),F['cards_without_effect_text'])
        self.assertEqual(audit['u008'],dict(cards=P['cards'],with_english_effect=P['cards_with_effect_text'],
                         missing_english_effect=F['cards_without_effect_text'],all_unparsed=True))
        # the rendered index must show the answered/open split, not just a topic line
        index=(ROOT/'data/mechanics/机制索引.md').read_text(encoding='utf-8')
        self.assertIn('## 未决问题（含已答子项与仍缺子项）',index)
        self.assertIn('已答：',index)
        self.assertIn('仍缺：',index)
    def test_official_online_pool(self):
        """The official online API pool is archived, hash-bound, and identical to v218 fields."""
        d=load()
        self.assertEqual(d['sources']['online-cards-f9b56861c741']['authority'],'official_online_api_pool')
        self.assertEqual(d['sources']['online-cards-zh-fd767652a82e']['authority'],'official_online_api_pool')
        pool=query('mechanism','official_online_pool')
        self.assertEqual(pool['status'],'documented')
        self.assertIn('1646',pool['mechanism']['statement'])
        self.assertIn('official_online_api_pool',d['sources'][pool['mechanism']['evidence'][0]['source']]['authority'])
        sup=query('mechanism','suppress_vs_covert')
        self.assertEqual(sup['status'],'documented')
        self.assertIn('可影响隐蔽单位',sup['mechanism']['statement'])
        self.assertEqual(sup['mechanism']['official_card_evidence']['card'],'hit_the_drop_point')
        self.assertIn('可影响隐蔽单位',sup['mechanism']['official_card_evidence']['text'])
        cmp=json.loads((ROOT/'artifacts/client/offline-vs-online.json').read_text(encoding='utf-8'))
        self.assertEqual(cmp['verdict'],'IDENTICAL')
        self.assertEqual(cmp['matched'],P['cards'])
        self.assertEqual(cmp['only_online_count'],0)
        self.assertEqual(cmp['only_offline_count'],0)
        self.assertEqual(sum(cmp['diff_counts'].values()),0)
        cov=json.loads((ROOT/'artifacts/client/online-cards/language-coverage-f9b56861c741.json').read_text(encoding='utf-8'))
        self.assertEqual(cov['cards'],P['cards'])
        self.assertEqual(cov['per_language_with_text']['en-EN'],P['cards_with_effect_text'])
        self.assertEqual(cov['cards_without_any_text'],F['cards_without_effect_text'])
        self.assertEqual(cov['cards_without_english_but_other_language'],0)
        self.assertEqual(sum(cov['no_english_by_type'].values()),F['cards_without_effect_text'])
    def test_card_clause_semantics(self):
        """Per-card clause semantics: index-only, hash-stable, with unknown clauses kept verbatim."""
        d=load()
        sem=query('semantics')
        self.assertEqual(sem['status'],'card-clauses-v1')
        s=sem['clause_summary']
        self.assertEqual(s['cards'],P['cards'])
        self.assertEqual(s['cards_with_effect_text'],P['cards_with_effect_text'])
        self.assertEqual(s['cards_without_effect_text'],F['cards_without_effect_text'])
        self.assertEqual(s['clauses'],P['clauses'])
        self.assertEqual(s['clauses_parsed_en'],P['clauses_parsed_en'])
        self.assertEqual(s['clauses_parsed_zh'],P['clauses_parsed_zh'])
        self.assertEqual(s['clauses_unknown_en'],0)
        self.assertEqual(s['clauses_unknown_zh'],0)
        self.assertEqual(s['cards_numbers_disagree'],25)
        self.assertEqual(sem['content_sha256'],P['semantics_sha'])
        one=query('semantics','102_grenadier')
        self.assertEqual(one['status'],'indexed_not_executable')
        self.assertEqual(one['clauses_en'],1)
        self.assertTrue(one['clauses'][0]['axes']==['veteran'])
        self.assertEqual(one['clauses'][0]['status'],'parsed')
        self.assertIn('Veteran',one['clauses'][0]['text'])
        blank=query('semantics','102_grenadier_vet_blank') if False else None
        # a card with no official effect text in any language
        no_text=next(r for r in (json.loads(l) for l in (SEM/f'clauses-{sem["content_sha256"]}.jsonl').read_text(encoding='utf-8').splitlines()) if not r['effect_text_present'])
        self.assertFalse(no_text['clauses'])
        self.assertFalse(no_text['clauses_zh'])
        self.assertFalse(no_text['effect_text_present'])
        # no clause may be unlabelled: every clause carries >=1 trigger/effect/target/keyword label,
        # and parsed+unknown must reconstruct the total clause count (no silent drops, no double count)
        unknown=0; labelled=0; total=0
        for row in (json.loads(l) for l in (SEM/f'clauses-{sem["content_sha256"]}.jsonl').read_text(encoding='utf-8').splitlines()):
            for c in (row.get('clauses') or []) + (row.get('clauses_zh') or []):
                total+=1
                if c['status']=='unknown':
                    self.assertTrue(c['text'].strip())
                    unknown+=1
                else:
                    self.assertTrue(c['effects'] or c['triggers'] or c['target'] or c['keywords'] or c['unit_types'],c['text'])
                    labelled+=1
        self.assertEqual((unknown,labelled),(0,P['clauses']))
        self.assertEqual(total, s['clauses_parsed_en']+s['clauses_parsed_zh']+s['clauses_unknown_en']+s['clauses_unknown_zh'])
        diff=json.loads((SEM/f'difference-classification-{sem["content_sha256"]}.json').read_text(encoding='utf-8'))
        self.assertEqual(diff['categories']['zh_states_keyword_state'],32)
        self.assertEqual(diff['categories']['number_needs_review'],25)
        self.assertEqual(diff['categories']['negation_needs_review'],P['cards_negation_disagree'])
        # 轮 419：语义层文本来源换成派生 219（EN 含 6 条按公告修订句）⇒ 关键词不一致 39→42，
        # 需人工复核的关键词项 7→10（其余类别 32/25/19 不变，residual_unknown 仍为 0）。
        self.assertEqual(diff['categories']['keyword_needs_review'],10)
        # the human-triage residue must be empty: every flagged card carries a decided cause
        sheet=json.loads((SEM/f'difference-review-sheet-{sem["content_sha256"]}.json').read_text(encoding='utf-8'))
        self.assertEqual(sheet['residual_unknown'],0)
        self.assertNotIn('needs_human',sheet['verdict_counts'])
        self.assertEqual(sum(sheet['verdict_counts'].values()),sheet['reviewed'])
        for tag, items in diff['samples'].items():
            for s in items:
                self.assertTrue(s['card'] and (s['en'] or s['zh']),tag)
    def test_client_encyclopedia_scope(self):
        d=load();self.assertEqual(len(d['client_encyclopedia']),P['help_articles'])
        self.assertTrue(all(not e['observed_match'] and not e['version_218_sync_verified'] and e['client_version'] is None for e in d['client_encyclopedia']))
        r=query('mechanism','suppress');self.assertEqual(r['status'],'partial')
        self.assertIn('最大防御力以及行动花费',r['client_evidence'][0]['text'])
        self.assertIn('下个回合结束',query('mechanism','pin')['client_evidence'][0]['text'])
        self.assertIn('伤害、花费和其他效果都将重置',query('mechanism','convert')['client_evidence'][0]['text'])
        self.assertIn('不算作攻击或对战',query('mechanism','fight')['client_evidence'][0]['text'])
        self.assertIn('攻击总部不算交战',query('mechanism','engagement')['client_evidence'][0]['text'])
        self.assertEqual(query('mechanism','salvaged')['status'],'client_documented_partial')
        self.assertEqual(query('interaction','suppress+repair')['status'],'unknown')
    def test_trace_scenarios(self):
        """ITEM-0042 scenario list: every timing gap has an observable scenario and no trace is faked."""
        import subprocess,sys
        t=json.loads((ROOT/'artifacts/mechanics/trace-scenarios.json').read_text(encoding='utf-8'))
        self.assertEqual(t['version'],'trace-scenarios-v2')
        self.assertEqual(t['client_version'],'1.60.27292')
        ids=[s['id'] for s in t['scenarios']]
        self.assertEqual(len(ids),len(set(ids)))
        for s in t['scenarios']:
            for f in ('id','gap','item','question','initial','actions','observe','rule'):
                self.assertTrue(s.get(f),f'{s.get("id")} missing {f}')
            # a scenario defines what to observe; a recorded result here would be fabricated evidence
            for k in ('events','recorded_at','evidence_files','result_vs_rule','conclusion'):
                self.assertNotIn(k,s,s['id'])
        gaps={u['id'] for u in load()['unresolved']}
        covered={g for s in t['scenarios'] for g in s['gap'].split('/')}
        self.assertTrue(covered<=gaps,covered-gaps)
        contracts=json.loads((ROOT/'artifacts/mechanics/timing-contracts.json').read_text(encoding='utf-8'))
        self.assertEqual(gaps-set(contracts['non_timing_gaps'])-covered,set(),'every timing gap needs a scenario')
        r=subprocess.run([sys.executable,'-X','utf8','tools/mechanics/verify_trace_scenarios.py'],
                         cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
    def test_timing_contracts(self):
        """ITEM-0043 contract table: every open timing sub-item is covered and nothing claims to be settled."""
        import subprocess,sys
        c=json.loads((ROOT/'artifacts/mechanics/timing-contracts.json').read_text(encoding='utf-8'))
        self.assertEqual(c['item'],'ITEM-0043')
        self.assertIn('U008',c['non_timing_gaps'])
        open_by_gap={u['id']:list(u.get('open_items') or []) for u in load()['unresolved']}
        by_id={b['id']:b for b in c['boundaries']}
        for gap,items in open_by_gap.items():
            if gap in c['non_timing_gaps']: continue
            for item in items:
                owners=c['coverage'].get(gap,{}).get(item) or []
                self.assertTrue(owners,f'{gap}: {item!r} is not covered')
                self.assertTrue(any(by_id[o]['role']=='gap' for o in owners),item)
                for o in owners:
                    self.assertIn([gap,item],by_id[o]['covers'],o)
        for b in c['boundaries']:
            self.assertIs(b['officially_verified'],False,b['id'])
            self.assertEqual(b['resolved'],b['source_kind']=='official_clause',b['id'])
            if b['source_kind']=='official_report':
                self.assertTrue(any(r.startswith('PLAYER-') for r in b['refs']),b['id'])
            if b['source_kind']=='client_trace_pending':
                self.assertTrue(b.get('trace'),b['id'])
        r=subprocess.run([sys.executable,'-X','utf8','tools/mechanics/build_timing_contracts.py','--verify-only'],
                         cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(json.loads(r.stdout)['result'],'PASS')
    def test_repro_checklist(self):
        """The human checklist is generated from the verified artifacts and never asks for a card that does not exist."""
        import subprocess,sys
        r=subprocess.run([sys.executable,'-X','utf8','tools/mechanics/render_repro_checklist.py'],
                         cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        out=json.loads(r.stdout)
        self.assertEqual(out['result'],'PASS')
        t=json.loads((ROOT/'artifacts/mechanics/trace-scenarios.json').read_text(encoding='utf-8'))
        self.assertEqual(out['scenarios'],len(t['scenarios']))
        md=(ROOT/'artifacts/mechanics/复现清单.md').read_text(encoding='utf-8')
        for s in t['scenarios']:
            self.assertIn(s['id'],md)
            self.assertIn(s['rule'],md)
            for o in s['observe']:
                self.assertIn(o,md)
        self.assertIn(t['client_version'],md)
    def test_domain_single_source_of_truth(self):
        """Derived facts have exactly one definition site and the structural invariants all hold."""
        import subprocess,sys
        # invariants are relationships and are never 'updated'; pins are the single frozen copy
        self.assertEqual(domain.invariant_failures(),[])
        self.assertEqual(domain.pin_drift(),[],'a pinned fact drifted; update domain.PINS deliberately or fix the bug')
        # the guard proves nothing else in tools/ restates a pinned value as a literal
        r=subprocess.run([sys.executable,'-X','utf8','tools/mechanics/fact_guard.py','--json'],
                         cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        guard=json.loads(r.stdout)
        self.assertEqual(guard['result'],'PASS')
        self.assertEqual(guard['duplicates'],0,guard['hits'])
        self.assertGreaterEqual(guard['pins'],30)
    def test_tool_ownership(self):
        """Every module under tools/ is accounted for by a work item, and every rule points at a real item."""
        import subprocess,sys
        r=subprocess.run([sys.executable,'-X','utf8','tools/mechanics/tool_ownership.py','--json'],
                         cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        data=json.loads(r.stdout)
        self.assertEqual(data['result'],'PASS')
        self.assertEqual(data['problems'],[])
        # the check must actually cover modules, not trivially pass on an empty set
        self.assertGreaterEqual(sum(data['counts'].values()),50)
        self.assertIn('ITEM-0044',data['counts'])
    def test_gate_registry(self):
        """Every gate is registered with both a coverage and a non-coverage list, and the cheap ones run.

        `chain.reproducible` and `items.pointers` are excluded here on purpose: both judge *freshness of the
        record*, and this suite runs inside the chain before the chain has re-recorded. They are enforced at
        the chain's tail and by gates.py, not from inside a run that is still writing.
        """
        import subprocess,sys
        r=subprocess.run([sys.executable,'-X','utf8','tools/mechanics/gates.py','--json',
                          '--exclude','chain.reproducible,items.pointers'],
                         cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(json.loads(r.stdout)['result'],'PASS')
        # the freshness gates must be registered even though they cannot run from here
        import gates as _gates
        ids={g['id'] for g in _gates.GATES}
        self.assertIn('items.pointers',ids)
        self.assertIn('chain.reproducible',ids)
        # an over-claiming gate is worse than no gate: both lists must be present and non-empty
        for g in _gates.GATES:
            self.assertTrue(g['covers'],g['id'])
            self.assertTrue(g['not_checked'],g['id'])
if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    write(ART/'tests.json',dict(result='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,
        predicate_cases=18,cli_cases=7,failures=len(result.failures),errors=len(result.errors),library_version=load()['library_version'],
        full_battle_simulation=False,formal_gates=domain.gate_summary()))
    sys.exit(0 if result.wasSuccessful() else 1)
