"""JSON CLI: exit 0 valid, 1 invalid, 2 indeterminate, 3 input/operational failure."""
import argparse
import json
import sys
from pathlib import Path
from validator import load_profile, validate

def main():
    p=argparse.ArgumentParser(); p.add_argument('request',type=Path)
    p.add_argument('--output',type=Path); p.add_argument('--profile',type=Path)
    args=p.parse_args()
    try:
        payload=json.loads(args.request.read_text(encoding='utf-8-sig'))
        result=validate(payload,load_profile(args.profile) if args.profile else None)
        text=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
        if args.output: args.output.write_text(text,encoding='utf-8')
        else:
            sys.stdout.reconfigure(encoding='utf-8'); print(text,end='')
        return {'valid':0,'invalid':1,'indeterminate':2}[result['status']]
    except (OSError,ValueError,KeyError,TypeError) as error:
        sys.stderr.reconfigure(encoding='utf-8'); print(str(error),file=sys.stderr); return 3
if __name__=='__main__': raise SystemExit(main())
