"""Probe the KARDS GraphQL card query shape step by step, capturing real error bodies."""
import json, urllib.error, urllib.request

URL = 'https://herokuapi.kards.com/graphql'
H = {'Content-Type': 'application/json', 'Accept': 'application/json', 'User-Agent': 'Mozilla/5.0',
     'Origin': 'https://decks.kards.com', 'Referer': 'https://decks.kards.com/'}

def q(label, query, variables=None):
    body = json.dumps({'query': query, 'variables': variables or {}}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, data=body, headers=H), timeout=60) as r:
            text = r.read().decode('utf-8', 'replace')
        print(f'--- {label}: OK')
        print('   ', text[:300].replace('\n', ' '))
        return text
    except urllib.error.HTTPError as e:
        print(f'--- {label}: HTTP {e.code}')
        print('   ', e.read().decode('utf-8', 'replace')[:500].replace('\n', ' '))
    except Exception as e:
        print(f'--- {label}: ERR {type(e).__name__} {str(e)[:160]}')

q('minimal', '{ cards(language: "en", first: 2) { pageInfo { count hasNextPage } edges { node { id cardId } } } }')
q('with-json', '{ cards(language: "en", first: 1) { edges { node { id cardId json } } } }')
q('spawnables-only', '{ cards(language: "en", first: 1, showSpawnables: true) { edges { node { id } } } }')
q('variables',
  'query getCards($language: String, $q: String) { cards(language: $language, first: 5, q: $q, showSpawnables: true) { edges { node { id cardId json } } } }',
  {'language': 'en', 'q': None})
