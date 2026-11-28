"""Capture already verified official 218 and partial historical 217 (never activate)."""
import sqlite3
from store import ROOT, DEFAULT, read, capture, difference
import json

report=read(ROOT/'artifacts/item-0003/official-verification.json')
with sqlite3.connect(f"file:{(ROOT/report['database']).as_posix()}?mode=ro",uri=True) as db:
    cards={n['cardId']:n for n in (json.loads(row[0]) for row in db.execute('SELECT raw_json FROM cards'))}
current=capture(218,cards,'https://herokuapi.kards.com/graphql; 保存采集 artifacts/item-0003/official-snapshot-2026-10-02','2026-10-02')
old=read(ROOT/'artifacts/item-0003/version-audit/version-217-batch-17.json')
historical={e['node']['cardId']:e['node'] for e in old['data']['cardsByName']['edges']}
prior=capture(217,historical,'https://herokuapi.kards.com/graphql; 官方217版仅3张局部样本，非完整卡池','2026-10-02')
delta=difference(prior,current)
consumer=DEFAULT/'consumer.json'
value={'release':current,'game_version':218,'policy':'显式绑定已验证218；新增快照不会自动切换推荐。升级须迁移规则、模式、导入映射与硬编码消费者后重验。'}
if consumer.exists() and read(consumer)!=value: raise ValueError('不覆盖现有消费者绑定')
consumer.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'current':current,'historical':prior,'cards':len(cards),'historical_sample':len(historical),'changed':len(delta['changed'])}))
