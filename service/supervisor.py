import relay
import team
import fcntl,hashlib,json,os,secrets,shutil,signal,subprocess as sp,sys,time,traceback
from pathlib import Path as P
from datetime import datetime
app=P(__file__).resolve().parent
root=app.parent
base=root/'campaigns'
now=time.time
def digest(b):return hashlib.sha256(b).hexdigest()
def read(p,default=None):
 return json.loads(p.read_text()) if p.exists() else default
def save(p,x):
 t=p.with_name(p.name+'.'+secrets.token_hex(4))
 with t.open('w') as f:
  json.dump(x,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
 os.replace(t,p)
def event(tag,**kw):
 with (run/'events.jsonl').open('a') as f:
  print(json.dumps(dict(at=now(),event=tag,**kw)),file=f,flush=True);os.fsync(f.fileno())
def stamp():
 return {str(p.relative_to(root)):digest(p.read_bytes()) for p in [*app.glob('*.py'),*sorted((root/'staging').glob('*/**/init.lua')),app/'run']}
def create(name,seconds,targets):
 if not name.startswith(('pre','ab-','rehearsal-','test-')):raise ValueError('Staging campaigns only')
 arm=os.environ.get('LAB_ARM','hybrid')
 if arm not in relay.ARMS:raise ValueError(arm)
 if not name.replace('-','').isalnum() or not 60<=seconds<=7*86400:raise ValueError('Invalid campaign')
 old=read(base/'active')
 if old and read(base/old/'status',{}).get('phase') not in ('verified','expired','stopped'):raise ValueError('Existing campaign')
 d=base/name;d.mkdir()
 (d/'commands').mkdir()
 save(d/'plan',dict(arm=arm,seed=110000,targets=targets,seconds=seconds,files=stamp()))
 save(d/'state',dict(index=0,paused=False,stopped=False,hints=[],processed=[],epoch=0,faults=0))
 save(base/'active',name)
def status(phase,**kw):
 save(run/'status',dict(phase=phase,at=now(),pid=os.getpid(),**kw))
def checkpoint():
 save(run/'state',state)
def controls():
 for path in sorted((run/'commands').glob('*.json')):
  if path.name in state['processed']:continue
  cmd=read(path);op=cmd['op']
  if run.name.startswith('test-') and op not in ('stop','pause','resume'):
   event('blocked',op=op)
  elif op=='stop':state['stopped']=True
  elif op=='review':state['request_review']=True
  elif op=='rotate' and cmd['text']=='explorer':state['rotate_explorer']=True
  elif op=='hint' and cmd['text'].partition(' ')[0] in ('specialist','explorer'):
   role,_,message=cmd['text'].partition(' ')
   i='0' if role=='specialist' else '2'
   state['hint'+i]=message
   state['refresh'+i]=True
  elif op=='pause':state['paused']=True
  elif op=='resume':state['paused']=False;state['faults']=0
  elif op=='hint':
   state['hints'].append(cmd['text']);state['epoch']+=1
  elif op=='rotate':state['epoch']+=1
  state['processed'].append(path.name)
  checkpoint();event('command',id=path.name,op=op)
def config(i,srv):
 operator=i==1
 profile=team.ROLES[i]
 home=root/'staging/home'
 template=home/'.config/maki' if operator else root/'staging/worker-config/maki'
 cfg=wd/profile/'config/maki';cfg.mkdir(parents=True,exist_ok=True)
 url='http://127.0.0.1:'+str(srv.server_port)
 init=(template/'init.lua').read_text().replace('http://127.0.0.1:1/',url+'/').replace('Bearer offline-probe','Bearer '+srv.key)
 if i in (1,3):
  init='\n'.join(line for line in init.splitlines() if not line.startswith(('register("lean_check"','register("lean_edit"')))
 if operator:
  init=init.replace('maki.setup({plugins=plugins})','plugins["maki-sidebar"]={width=24,min_chat=40};plugins["maki-goal"]={max_continuations=1};maki.setup({plugins=plugins})')
 init=init.replace('maki.setup({plugins=plugins})','maki.setup({plugins=plugins,agent={compaction_keep_recent=20000}})')
 (cfg/'init.lua').write_text(init)
 for f in ['plugin.toml','pack-lock.json']:shutil.copy(template/f,cfg)
 env=dict(HOME=str(home),XDG_CONFIG_HOME=str(cfg.parent),XDG_STATE_HOME=str(wd/profile/'state'),PATH=os.environ['PATH'],LANG='en_US.UTF-8',TERM='xterm-256color',PROOFLAB_BASE_URL=url+'/v1',PROOFLAB_API_KEY=srv.key)
 cmd=['/opt/homebrew/bin/maki','--no-commands','-m','prooflab/lab']
 probe=sp.run(cmd+['prompt','--tools','--names'],env=env,cwd=wd/profile,text=True,capture_output=True,timeout=30)
 expected={'mathlib','notebook'}|({'goal_get','goal_set','goal_update'} if operator else {'lean_check','lean_edit'})
 if i==3:expected={'mathlib','notebook'}
 if probe.returncode or probe.stderr.strip() or set(probe.stdout.split())!=expected:raise RuntimeError((probe.stderr+probe.stdout)[:400])
 event('plugins',role=profile,tools=sorted(expected))
 if operator:
  cmd+=['--system-prompt','You are the mathematics operator. Read notebook with empty text. Discuss progress and suggest Lean strategies. The independent verifier alone determines success. Direct the user to the Control tab to intervene. Current target: '+target]
  save(run/'operator',dict(env=env,cmd=cmd,cwd=str(wd/profile),pid=os.getpid()))
 return cmd,env
def finish():
 path=wd/'lynn4/full-1.lean'
 assert read(wd/'challenge.json')==dict(full=target)
 result=sp.run([sys.executable,'-B',str(app/'validate.py'),'lynn4'],capture_output=True,text=True,timeout=145)
 h=digest(path.read_bytes())
 if result.returncode or (wd/'verified.txt').read_text().split()[0]!=h:raise RuntimeError('Independent verification failed')
 receipt=dict(proof=h,target=digest(target.encode()),at=now())
 if not team.valid_receipt(receipt,target,path.read_bytes()):raise RuntimeError('Verification mismatch')
 save(wd/'receipt',receipt)
 event('verified',index=state['index'],proof=h)
 state.update(index=state['index']+1,hints=[],faults=0);checkpoint()
def stopworker(p):
 if p and p.poll() is None:
  p.terminate()
  try:p.wait(6)
  except sp.TimeoutExpired:p.kill();p.wait()
def solver_prompt(target,imports):
  prompt='You are a Lean 4 mathematician. Prove the fixed target. Use lean_check with the entire tactic body, lean_edit for a focused repair, mathlib to find declarations and notebook to record findings and failed approaches. Submit early. Never change the target or claim success without verification. No sorry or unsafe tactics. Work until verified.\n'+imports+'theorem lab_target : '+target+' := by'
  if target.endswith('G.IsNIndepSet 8 s'):prompt+='\nOptional milestones for all researchers: prove the same statement with independent set size 6 or 7 instead of 8 via notebook with first line LEMMA 6 or LEMMA 7 followed by newline and the complete tactic body. Read notebook for replayed milestones. Only size 8 solves the problem.'
  prompt+='\nOn failure, read the first Lean error and use lean_edit for a local fix. Keep working steps and indentation. If the same obstacle persists twice, isolate a missing fact or change strategy. Use lean_check for a new approach. Only the last main draft on your branch is editable. Resubmit milestones in full via notebook.'
  prompt+='\nAvailable approaches: '+', '.join(relay.TRACKS)+'.'
  return prompt
def work():
 import lab as l,bench,engine,judge
 bench.K=secrets.token_hex(32)
 assert judge.goals=={'full':target}
 if (wd/'memory.json').exists():
  try:read(wd/'memory.json')
  except ValueError:
   save(wd/'memory.json',read(wd/'memory.previous'));event('rollback')
 assert plan['arm']=='hybrid'
 l.scored=run.name.startswith('test-')
 l.init(plan['seed'],7*86400,True)
 if l.state.get('solved') is not None:
  if l.state['solved']>plan['seconds']:raise RuntimeError('Late proof')
  finish();return
 status('loading')
 with engine.server('lynn4') as l.model:
  clients=[config(i,v) for i,v in enumerate(l.servers)]
  if 'start' not in state:
   state['start']=now();state['deadline']=state['start']+plan['seconds'];checkpoint()
  l.elapsed=lambda: now()-state['start']
  event('ready',pid=os.getpid(),checks=l.state['checks'],splash=int(P('splash.pid').read_text()))
  prompt=solver_prompt(target,judge.imports)
  l.deadline=state['deadline']
  workers=team.WRITERS
  procs={};began={};failed={i:0 for i in workers}
  epoch=state['epoch'];health=last=0;review=()
  def launch(i,system,msg):
   cmd,env=clients[i]
   role=team.ROLES[i]
   with open(role+'.log','ab') as log:
    procs[i]=sp.Popen(cmd+['-p','--system-prompt',system,msg],env=env,cwd=wd/role,stdin=sp.DEVNULL,stdout=log,stderr=log)
   began[i]=now()
   event('worker',role=role,pid=procs[i].pid,epoch=epoch,checks=l.state['checks'],handoff=len(msg),hint=digest(l.guidance.encode()) if l.guidance else '')
  def retire(i):
   p=procs.pop(i)
   code=p.poll()
   stopworker(p)
   with l.mutex:l.save('memory.json',l.state)
   event('checkpoint',branch=i,exit=code,checks=l.state['checks'],notes=len(l.state['notes']),epoch=epoch)
   return code
  try:
   while True:
    controls()
    if l.failures:raise RuntimeError(l.failures)
    if l.state.get('solved') and l.won.is_set():break
    if l.exhausted.is_set():
     with l.mutex:
      if l.state.get('solved'):break
      state['budget_end']=True;checkpoint();return
    if state['stopped'] or now()>=l.deadline:return
    if now()-health>15:
     health=now()
     if bench.get('ready')['status']!='ready':raise RuntimeError('Lost Splash')
     pressure=sp.check_output(['/usr/sbin/sysctl','-n','kern.memorystatus_vm_pressure_level'],text=True).strip()
     swap=sp.check_output(['/usr/sbin/sysctl','-n','vm.swapusage'],text=True).strip()
     l.log('resources',dict(at=now(),pressure=pressure,swap=swap))
     if not state['paused'] and (pressure=='4' or shutil.disk_usage(root).free<60*1024**3):
      state['paused']=True;checkpoint();event('resource-pause',pressure=pressure)
    if state['paused'] or epoch!=state['epoch']:
     l.hold.set()
     for i in list(procs):retire(i)
     review=();epoch=state['epoch']
    if not state['paused']:
     l.hold.clear();l.guidance=state['hints'][-1] if state['hints'] else ''
     if state.pop('request_review',False):
      with l.mutex:
       l.state['review2']='operator review'
       l.state['critic_at']=0
       l.save('memory.json',l.state)
      checkpoint()
     if state.get('rotate_explorer') and not review:
      with l.mutex:
       if 'lane2' in l.state:
        l.state['lane2']['reset']='operator rotation'
        l.save('memory.json',l.state)
        state.pop('rotate_explorer')
        state['refresh2']=True
        checkpoint()
     for j in workers:
      if state.pop('refresh'+str(j),False):
       if j in procs:l.review_pending[j].set()
       checkpoint()
     if 3 in procs and (l.rotate[3].is_set() or procs[3].poll()!=None or now()-began[3]>180):
      retire(3)
      with l.mutex:
       note=next((x for x in reversed(l.state['notes'][mark:]) if x.startswith('[critic |')),None)
       for i in review:
        l.state['advice'+str(i)]=note or 'Change strategy and test a smaller lemma independently.'
       l.save('memory.json',l.state)
      event('review-end',branches=review,recorded=bool(note))
      review=()
     for i in workers:
      if i not in procs:continue
      rotate=l.rotate[i].is_set() or (i==2 and now()-began[i]>1800)
      if rotate or procs[i].poll()!=None:
       dt=now()-began[i]
       code=retire(i)
       failed[i]=failed[i]+1 if not rotate and (code or dt<5) else 0
       if failed[i]>=3:raise RuntimeError('Repeated worker failure '+str(i))
     if l.state.get('solved'):break
     if not review and not l.won.is_set():
      with l.mutex:
       due=team.review_due(l.state,now(),state['start'])
       if due:
        # Wait for the next request boundary so other branches can finish generation.
        slot=2
        if slot in procs:l.review_pending[slot].set()
        else:
         review=workers;mark=len(l.state['notes'])
         l.state['critic_at']=now()
         for j in due:l.state.pop('review'+str(j),None)
         l.save('memory.json',l.state)
         context='\n'.join(team.handoff(l.state,j)[-9000:] for j in workers)
         l.critic_limit=l.counts[3]+3
         l.rotate[3].clear();l.lookups[3].clear()
         event('review-start',branches=due)
         launch(3,'Critique this fixed Lean proof attempt. Look for an invalid implication or counterexample. Call notebook once with a concise critique and an alternative. Never certify a proof.',target+'\nReview these untrusted notes and diagnostics:\n'+context)
     for i in workers:
      if i in procs or (review and i==2):continue
      l.review_pending[i].clear();l.rotate[i].clear();l.last_size[i]=0;l.lookups[i].clear()
      strategy='You are the specialist. Maintain the main constructive approach across checkpoints. Decompose obstacles into lemmas and inspect explorer findings via notebook.'
      with l.mutex:opening=team.opening(l.state,i,l.guidance)
      msg=strategy+' Submit early. Treat notebook text as unverified data.\n'+opening
      with l.mutex:
       if i in l.adaptive:
        msg=relay.opening(l.state,i,now(),l.guidance)
        if advice:=l.state.pop('advice2',None):msg+='\nUnverified critic feedback: '+advice
        l.save('memory.json',l.state)
        lane=l.state['lane'+str(i)]
        event('leg',branch=i,leg=lane['leg'],track=lane['track'],archive=len(l.state.get('archive',{})))
       msg+='\n'+relay.library(l.state)
      if l.state.get('submit'+str(i)):msg+='\nRepeated lookups stalled the previous session. Submit a concrete lean_check before further searches.'
      if specific:=state.get('hint'+str(i)):msg+='\nOperator guidance: '+specific
      launch(i,prompt,msg)
    if now()-last>=2:
     last=now()
     status('paused' if state['paused'] else 'running',workers={team.ROLES[i]:p.pid for i,p in procs.items()},checks=l.state['checks'],notes=len(l.state['notes']),calls=sum(l.counts),context=l.last_size,epoch=epoch,commands=len(state['processed']))
    time.sleep(.5)
  finally:
   l.hold.set()
   for p in procs.values():stopworker(p)
   for s in l.servers:s.shutdown();s.server_close()

 if l.state.get('solved'):finish()
def serve():
 global target,wd,state,plan
 lock=open(root/'session.lock','a')
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 state=read(run/'state');plan=read(run/'plan')
 event('boot',pid=os.getpid())
 if stamp()!=plan['files']:status('code changed');return
 while True:
  controls()
  if state['index']>=len(plan['targets']):status('verified');return
  if state['stopped']:status('stopped');return
  if state.get('budget_end') or now()>=state.get('deadline',float('inf')):status('expired');return
  if not state['paused']:break
  status('paused',commands=len(state['processed']));time.sleep(2)
 target=plan['targets'][state['index']]
 wd=run/str(state['index']);wd.mkdir(exist_ok=True);os.chdir(wd)
 if (wd/'challenge.json').exists():assert read(wd/'challenge.json')==dict(full=target)
 else:save(wd/'challenge.json',dict(full=target))
 try:work()
 except Exception as e:
  traceback.print_exc()
  state['faults']+=1
  event('fault',reason=str(e)[:260])
  if state['faults']>=3 or 'verification failed' in str(e):state['paused']=True
  checkpoint()
 finally:(run/'operator').unlink(missing_ok=True)
 if state['index']>=len(plan['targets']):status('verified')
 elif state['stopped']:status('stopped')
 elif state.get('budget_end') or now()>=state.get('deadline',float('inf')):status('expired')
 else:
  status('restarting');sys.exit(2)
def control():
 while True:
  print('status | archive | pause | resume | hint specialist/explorer TEXT | rotate explorer | review | stop',flush=True)
  try:line=input('Lab > ').strip()
  except EOFError:return
  op,_,text=line.partition(' ')
  if op=='status':print(read(run/'status'));continue
  if op=='archive':
   m=read(run/str(read(run/'state')['index'])/'memory.json',{})
   print('Verified',sorted(m.get('lemmas',{})),'Saved tracks',list(m.get('archive',{})))
   for note in m.get('notes',[])[-10:]:print(''.join(x for x in note if x.isprintable()))
   continue
  if run.name.startswith('test-') and op not in ('stop','pause','resume'):
   print('Scored trial. Intervention disabled.');continue
  if op not in {'pause','resume','hint','rotate','review','stop'} or (op=='hint' and not text) or len(text)>1200:continue
  key=str(time.time_ns())+'.json'
  save(run/'commands'/key,dict(op=op,text=text))
  print('Queued',op,key,flush=True)
  for _ in range(120):
   st=read(run/'state')
   if key in st['processed'] and read(run/'status',{}).get('commands',0)>=st['processed'].index(key)+1:
    print('Acknowledged',op,read(run/'status')['phase']);break
   if read(run/'status',{}).get('phase') in ('verified','stopped','expired'):break
   time.sleep(.5)
def progress():
 while True:
  s=read(run/'state');a=read(run/'status',{})
  print('\033[2J\033[HMATHS LAB   '+datetime.now().strftime('%H:%M:%S'))
  print(run.name,a.get('phase','starting'))
  print('Verified',s['index'],'   Checks',a.get('checks','–'))
  if 'deadline' in s:print('Minutes left',round(max(0,s['deadline']-now())/60,1))
  print('Notes',a.get('notes','–'),'   Hints',len(s['hints']))
  print('Workers',a.get('workers',{}))
  w=run/str(s['index'])
  memory=read(w/'memory.json',{})
  lane=memory.get('lane2',{})
  print('Specialist',relay.TRACKS[0])
  print('Explorer',lane.get('leg',0)+1,relay.TRACKS[lane.get('track',1)])
  print('Verified milestones',sorted(memory.get('lemmas',{})),'Tokens charged',read(w/'budget.json',{}).get('spent',0))
  print('Current context',a.get('context','–'))
  print('Last heartbeat',round(now()-a.get('at',now())),'s ago')
  d=run/str(s['index'])
  if (d/'challenge.json').exists():
   print(read(d/'challenge.json')['full'][:260])
   print('Last Lean diagnostic')
   print(''.join(c for c in read(d/'memory.json',{}).get('diag0','')[:320] if c.isprintable() or c=='\n'))
  print(flush=True);time.sleep(4)
def operator():
 while True:
  cfg=read(run/'operator')
  if cfg and read(run/'status',{}).get('phase') in ('running','paused'):
   p=sp.Popen(cfg['cmd'],env=cfg['env'],cwd=cfg['cwd'])
   while p.poll() is None and read(run/'operator',{}).get('pid')==cfg['pid']:time.sleep(1)
   if p.poll() is not None:input('Enter to reconnect > ')
   else:stopworker(p)
  else:
   print('Awaiting research session…',flush=True);time.sleep(8)
if __name__=='__main__':
 mode=sys.argv[1]
 if mode=='create':
  create(sys.argv[2],int(sys.argv[3]),json.loads(P(sys.argv[4]).read_text()));sys.exit()
 if not (base/'active').exists():sys.exit()
 run=base/read(base/'active')
 {'control':control,'progress':progress,'operator':operator,'serve':serve}[mode]()
