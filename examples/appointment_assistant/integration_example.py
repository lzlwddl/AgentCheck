"""Small installed-package example; no model, demo host or hand-built proposal."""
import argparse
import json
from host import CASE_NAMES, run_case

if __name__ == '__main__':
    p=argparse.ArgumentParser(description='独立预约宿主的合成输入核对；无真实日历写入')
    p.add_argument('--case',choices=CASE_NAMES,default='wrong_pass')
    print(json.dumps(run_case(p.parse_args().case).snapshot(),ensure_ascii=False,indent=2))
