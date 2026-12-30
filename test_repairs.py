"""Real compiler, isolated proof state, no calls to a model."""
import json, os, sys, tempfile, subprocess, hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'service'))
os.environ.update(PLAYER='lynn4',CC='2',EFFORT='high')
with tempfile.TemporaryDirectory() as tmp:
 os.chdir(tmp)
 target='∀ n : ℕ,\n  n = n →\n  n = n'
 Path('challenge.json').write_text(json.dumps({'full':target}))
 import lab,judge,relay,team
 lab.init(11,180,True)
 try:
  relay.opening(lab.state,2,0,'')
  draft='intro n h\nhave e : True := by trivial\nexact e'
  feedback=lab.check(draft,0)
  assert 'REPLACE 3 3' in feedback and '3|exact e' in feedback and 'Type mismatch' in feedback,feedback
  assert 'Already tried' in lab.check(draft,0) and lab.state['checks']==1
  assert 'REPLACE 3 3' in team.handoff(json.loads(Path('memory.json').read_text()),0)
  assert 'Invalid edit' in lab.check('REPLACE 5 5\nexact h',0,True)
  for text,edit in [('import Mathlib',False),('REPLACE 3 3\nsorry',True)]:
   rejection=lab.check(text,0,edit)
   assert 'previous draft is still editable' in rejection and '3|exact e' in rejection
   assert json.loads(Path('memory.json').read_text())['body0']==draft
  assert lab.state['body0']==draft and lab.state['checks']==1
  blocked=lab.check('intro n h\nsorry',2)
  assert 'REPLACE 2 2' in blocked and 'Forbidden' in blocked,blocked
  for step in ('apply?', 'exact?', '  #check Nat', '/- note -/'):
   assert 'REPLACE 2 2' in lab.check('intro n h\n'+step,2),step
  assert 'unsolved goals' in lab.check('intro n h',2)
  assert 'Trial closed' in lab.check('exact h',3)
  assert not lab.won.is_set() and lab.state['body0']==draft
  assert 'VERIFIED' in lab.check('REPLACE 3 3\nexact h',0,True)
  expected=draft.replace('exact e','exact h')
  assert lab.state['body0']==expected and judge.goals=={'full':target}
  assert json.loads(Path('checks.jsonl').read_text().splitlines()[-1])['edit']
  proof=Path('lynn4/full-1.lean')
  assert proof.read_text()==judge.source('full',expected)
  subprocess.run([sys.executable,'-B',str(root/'service/validate.py'),'lynn4'],check=True)
  assert Path('verified.txt').read_text().split()[0]==hashlib.sha256(proof.read_bytes()).hexdigest()
  print('Multiline repair accepted and replayed, placeholders and incomplete proofs rejected')
 finally:
  for s in lab.servers:s.shutdown();s.server_close()
