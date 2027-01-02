from pathlib import Path
import sys,json,hashlib,textwrap

import judge
state=json.loads(Path("memory.json").read_text())
if state.get("discovery"):
    import library
    plan=json.loads(Path("../plan").read_text())
    if not plan["discovery"]:raise ValueError("Discovery disabled")
    library.configure(plan)
    library.bootstrap(state)
f=next(Path(sys.argv[1]).glob('full-*.lean'));s=f.read_text()
prefix, suffix = judge.source('full', 'REPLAY_BODY').split('  REPLAY_BODY')
b = textwrap.dedent(s.removeprefix(prefix).removesuffix(suffix))
assert s==judge.source('full',b)
ok,ax=judge.check('full',b)
print(f,ok,ax[:160]);assert ok
Path('verified.txt').write_text(hashlib.sha256(s.encode()).hexdigest()+' '+ax)
