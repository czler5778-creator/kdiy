import json, re
from pathlib import Path
s = '\n'.join(p.read_text(encoding='utf-8') for p in Path('artifacts/item-0003').glob('official-*.js'))
for match in re.finditer(r'\["\\n  query', s):
    value, _ = json.JSONDecoder().raw_decode(s[match.start()+1:])
    if 'showReserved' in value or 'cardsByName' in value:
        print(value)
    if 'showReserved' in value:
        Path('artifacts/item-0003/official-cards-query.graphql').write_text(value, encoding='utf-8')
    if 'cardsByName' in value and 'importId' in value:
        Path('artifacts/item-0003/official-history-query.graphql').write_text(value, encoding='utf-8')
