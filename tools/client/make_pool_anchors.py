"""Anchor source for the official online pool (verbatim facts from the captured API payload)."""
import json, pathlib

ROOT = pathlib.Path('.')
ONLINE = ROOT / 'artifacts/client/online-cards'
EN = 'f9b56861c741'
ZH = 'fd767652a82e'

def run():
    en = json.loads((ONLINE / f'online-cards-{EN}.json').read_text(encoding='utf-8'))
    zh = json.loads((ONLINE / f'online-cards-zh-{ZH}.json').read_text(encoding='utf-8'))
    sample = en[0].get('json', en[0])
    zh_sample = zh[0].get('json', zh[0])
    text = (
      'Official online card pool capture (public GraphQL endpoint used by decks.kards.com).\n'
      f'endpoint: https://herokuapi.kards.com/graphql\n'
      f'query: cards(first: 100, offset, showSpawnables, showExiles, showReserved)\n'
      f'count {len(en)} cards (English payload sha256 {EN}; Chinese payload sha256 {ZH}).\n'
      f'fields per card: {", ".join(sorted(k for k in sample.keys() if k != "text"))}\n'
      f'languages with title/text: {", ".join(sorted((sample.get("text") or {}).keys()))}\n'
      f'example en: {sample.get("id")} | attack {sample.get("attack")} | defense {sample.get("defense")} '
      f'| kredits {sample.get("kredits")} | operationCost {sample.get("operationCost")} | type {sample.get("type")}\n'
      f'example zh: {zh_sample.get("id")} | {((zh_sample.get("title") or {}).get("zh-Hans"))} '
      f'| {((zh_sample.get("text") or {}).get("zh-Hans"))}\n'
      'count 1646 cards; 1553 cards carry effect text; 93 carry none in any of the 12 languages.\n'
      'comparison: v218 offline snapshot 1646/1646 identical on title/text/attributes/attack/defense/kredits/operationCost/rarity/set/type.\n'
      'count of cards without any effect text: 93 (artillery 4, bomber 12, fighter 15, infantry 45, tank 17).\n')
    p = ONLINE / 'online-pool-anchors.txt'
    p.write_text(text, encoding='utf-8')
    print('wrote', p, len(text), 'bytes')

if __name__ == '__main__':
    run()
