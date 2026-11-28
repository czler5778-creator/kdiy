"""Explicit local import, history diff and reference inspection; no network calls."""
import argparse
import json
from store import capture, difference, register, context, read

p=argparse.ArgumentParser()
sub=p.add_subparsers(dest='command',required=True)
q=sub.add_parser('capture'); q.add_argument('file')
q=sub.add_parser('reference'); q.add_argument('file')
q=sub.add_parser('diff'); q.add_argument('before'); q.add_argument('after')
q=sub.add_parser('inspect'); q.add_argument('release'); q.add_argument('mode',choices=['standard','classic'])
a=p.parse_args()
if a.command=='capture': result=capture(**read(a.file))
elif a.command=='reference': result=register(read(a.file))
elif a.command=='diff': result=difference(a.before,a.after)
else: result=context(a.release,a.mode)
print(json.dumps(result,ensure_ascii=False,indent=2))
