"""Compatibility entry point; rerun current ITEM-0017 receipts before recording."""
from verify_item0017 import run

def record():
    return run(record=True)

if __name__=="__main__":
    record()
