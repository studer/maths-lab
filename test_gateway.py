import os,sys,types
os.environ.update(PLAYER='lynn4',CC='2',EFFORT='high')
sys.modules['verifier']=types.SimpleNamespace(mini_imports='')
import sys, os, json, io, tempfile, threading
from pathlib import Path as P
base=P(__file__).resolve().parent
sys.path.insert(0,str(base/'service'))
with tempfile.TemporaryDirectory() as tmp:
 os.chdir(tmp)
 target=json.loads((base/'target.json').read_text())[0]
 P('challenge.json').write_text(json.dumps({'full':target}))
 import lab,relay,judge,bench
 bench.req=lambda *args: (_ for _ in ()).throw(AssertionError('network disabled'))
 lab.init(110000,3600,True)
 assert lab.adaptive=={2}
 lab.model='mock'
 lab.milestones={n:relay.milestone(target,n) for n in ('6','7')}
 try:
  for i in (2,):relay.opening(lab.state,i,0,'')
  lab.lookups[2].add('duplicate')
  for _ in range(5): lab.search('duplicate',2)
  assert not lab.rotate[2].is_set()
  lab.search('duplicate',2)
  assert lab.rotate[2].is_set() and not lab.rotate[0].is_set()
  assert lab.state['submit2']
  lab.rotate[2].clear()
  original=judge.check
  calls=[]
  def fakecheck(k,b):
   calls.append((k,judge.goals[k]))
   return (b=='pass','mock')
  judge.check=fakecheck
  assert 'verified' in lab.lemma('LEMMA 7\npass',0)
  assert lab.lemma('LEMMA 6\nfail',2)=='mock'
  assert len(calls)==3 and judge.goals=={'full':target} and not lab.won.is_set()
  assert set(lab.state['lemmas'])=={'7'}
  judge.check=original
  assert not lab.lemma('LEMMA 8\npass',2).startswith('Auxiliary')
  class H:
   def reply(self,*args):self.response=args
   def send_response(self,*a):pass
   send_header=end_headers=send_response
   stream=lab.Handler.stream
   chat=lab.Handler.chat
  lab.state['lane2']['last']=0
  lab.state['body0']='persistent draft'
  for _ in range(4): lab.failed_step(0,'same error')
  assert not lab.rotate[0].is_set() and 'review0' in lab.state
  h=H();h.wfile=io.BytesIO()
  h.chat({'messages':[]},2)
  assert h.response[1]==409 and lab.rotate[2].is_set()
  relay.opening(lab.state,2,lab.time.time(),'')
  assert lab.state['lane2']['track']==2 and lab.state['body0']=='persistent draft'
  assert 'lane0' not in lab.state and not lab.rotate[0].is_set()
  lab.rotate[2].clear()
  lab.critic_limit=3
  def fake(url,data,timeout):
   assert 0<data['max_tokens']<=relay.CAP
   return io.BytesIO(b'data: {"usage":{"completion_tokens":117,"prompt_tokens":341}}\n')
  bench.req=fake
  for i in [0,3]:h.chat({'messages':[]},i)
  assert lab.budget=={'spent':234,'pending':{}}
  def overlap(*args):
   # The next request reserves on the same branch before this handler exits.
   relay.reserve(lab.budget,0,500)
  lab.log=overlap
  h.chat({'messages':[]},0)
  relay.settle(lab.budget,0,50)
  assert lab.budget=={'spent':401,'pending':{}}
  def interrupted(*args):raise ConnectionResetError()
  bench.req=interrupted
  try:h.chat({'messages':[]},0)
  except ConnectionResetError:pass
  else:raise AssertionError('stream failure not propagated')
  assert lab.budget['uncertain']>0 and not lab.budget['pending']
  assert lab.budget['spent']==401+lab.budget['uncertain']
  lab.budget['spent']=relay.CAP
  h.chat({'messages':[]},0)
  assert lab.exhausted.is_set()
  print('Mock gateway passed, auxiliary replay, no false win, reset, shared critic charge, budget stop')
 finally:
  for s in lab.servers:s.shutdown();s.server_close()
