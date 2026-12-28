"""Run only with the accelerator idle. No model calls or benchmark workspace."""
import json,tempfile,sys,os
from pathlib import Path as P
base=P(__file__).resolve().parent
sys.path.insert(0,str(base/'service'))
target=json.loads((base/'target.json').read_text())[0]
with tempfile.TemporaryDirectory() as d:
 os.chdir(d)
 P('challenge.json').write_text(json.dumps({'full':target}))
 import judge,relay
 for size in ['6','7','8']:
  judge.goals['test']=relay.milestone(target,size) if size!='8' else target
  ok,diag=judge.check('test','intro G')
  assert not ok and 'unsolved goals' in diag and 'unknown identifier' not in diag,diag[:500]
  assert not judge.check('test','sorry')[0]
  print('Parsed and refused incomplete size',size)
 judge.goals['test']='True'
 assert judge.check('test','trivial')[0]
 assert judge.goals['full']==target
 print('Lean positive control passed')
