import relay
import mission
import team,discovery
import fcntl,hashlib,json,os,secrets,shutil,subprocess as sp,sys,time,traceback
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
 templates=[root/'staging'/folder/name for folder in ('home/.config/maki','worker-config/maki')
            for name in ('init.lua','plugin.toml','pack-lock.json')]
 return {str(p.relative_to(root)):digest(p.read_bytes()) for p in [*app.glob('*.py'),*templates,app/'tools.lua',app/'run',root/'watch.py']}
def create(name,seconds,targets,paused=False):
 if not name.startswith(('pre','ab-','rehearsal-','test-','mission-')):raise ValueError('Use mission-, rehearsal- or test-')
 arm=os.environ.get('LAB_ARM','hybrid')
 if arm not in relay.ARMS:raise ValueError(arm)
 if not name.replace('-','').isalnum() or not 60<=seconds<=7*86400:raise ValueError('Invalid campaign')
 old=read(base/'active')
 if old and read(base/old/'status',{}).get('phase') not in ('verified','expired','stopped'):raise ValueError('Existing campaign')
 d=base/name
 if d.exists():raise ValueError('Name already used. Resume with watch.py or choose a fresh name.')
 profile=mission.parse(targets,timed=name.startswith('mission-'))
 inherited=mission.preflight(profile)
 d.mkdir()
 (d/'commands').mkdir()
 w=d/'0';w.mkdir()
 save(w/'challenge.json',dict(full=profile['targets'][0]))
 memory=dict(checks=0,notes=[],seen={},lemmas=inherited,discovery=profile['discovery'])
 save(w/'memory.json',memory)
 save(w/'memory.previous',memory)
 save(d/'plan',dict(arm=arm,seed=110000,seconds=seconds,files=stamp(),**profile))
 save(d/'state',dict(index=0,paused=paused,stopped=False,hints=[],processed=[],epoch=0,faults=0))
 save(base/'active',name)
 print('Created',name,'| seconds',seconds,'| tokens',profile['token_budget'] or 'time only','| inherited',list(inherited))
def status(phase,**kw):
 kw['research']=team.metrics(read(run/'0/memory.json',{}))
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
  elif op=='restart':state['restart']=True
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
 if i in team.WRITERS:
  tools=(app/'tools.lua').read_text().splitlines()
  init+='\n'+'\n'.join(t for t in tools if plan['discovery'] or not t.startswith('register("lean_lemma"'))
 if i==2 and plan['discovery']:
  init+='\nregister("conjecture","Line one: explain usefulness. Then a complete closed Lean proposition starting ∀ ... No name, body or proof. Wait for critique.")'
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
 expected={'mathlib','notebook'}|({'goal_get','goal_set','goal_update'} if operator else {'lean_check','lean_edit','lean_scratch','lean_lemma','draft'})
 if i==2 and plan['discovery']:expected.add('conjecture')
 if i in team.WRITERS and not plan['discovery']:
  expected.remove('lean_lemma')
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
 # The independent process also rebuilds every named lemma.
 timeout=145+200*len(read(wd/'memory.json').get('verified',{}))
 result=sp.run([sys.executable,'-B',str(app/'validate.py'),'lynn4'],capture_output=True,text=True,timeout=timeout)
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
def solver_prompt(target,imports,milestones):
  prompt='You are a Lean 4 mathematician. Prove the fixed target. Use lean_check with the entire tactic body, lean_edit for a focused repair, mathlib to find declarations and notebook to record findings and failed approaches. Submit early. Never change the target or claim success without verification. No sorry or unsafe tactics. Work until verified.\n'+imports+'theorem lab_target : '+target+' := by'
  if plan['discovery']:
   prompt+='\nWork on assigned claims with lean_lemma. The explorer proposes a useful quantified statement with conjecture. A critic screens it. The specialist proves the oldest active claim and the explorer the second. Only use verified declarations. Avoid restating the target. Submit a new conjecture only if you can explain why it helps.'
  else:prompt+=mission.instructions(milestones)
  prompt+='\nOn failure, read the first Lean error and use lean_edit for a local fix. Keep working steps and indentation. If the same obstacle persists twice, isolate a missing fact or change strategy. Use lean_check for a new approach. Only the last main draft on your branch is editable. Use lean_scratch to experiment without overwriting a draft and draft save or restore ID to revisit a checkpoint.'
  prompt+='\nAvailable approaches: '+', '.join(relay.TRACKS)+'.'
  return prompt
def work():
 import lab as l,bench,engine,judge,archive,library
 bench.K=secrets.token_hex(32)
 assert judge.goals=={'full':target}
 if (wd/'memory.json').exists():
  try:read(wd/'memory.json')
  except ValueError:
   save(wd/'memory.json',read(wd/'memory.previous'));event('rollback')
 assert plan['arm']=='hybrid'
 l.token_budget=plan['token_budget']
 l.milestones={k:item['statement'] for k,item in plan['milestones'].items()}
 l.scored=run.name.startswith('test-')
 l.init(plan['seed'],7*86400,True)
 if l.state.get('discovery')!=plan['discovery']:raise ValueError('Discovery setting changed')
 if plan['discovery']:
  import library
  status('replaying')
  library.configure(plan)
  l.toolchain=library.bootstrap(l.state)
  l.save('memory.json',l.state)
  event('replayed',verified=list(l.state['verified']),heads=l.state.get('heads',{}))
 if l.state.get('solved') is not None:
  if l.state['solved']>plan['seconds']:raise RuntimeError('Late proof')
  finish();return
 import lookup
 lookup.validate_index()
 status('loading')
 with engine.server('lynn4') as l.model:
  clients=[config(i,v) for i,v in enumerate(l.servers)]
  if 'start' not in state:
   state['start']=now();state['deadline']=state['start']+plan['seconds'];checkpoint()
  for i in team.WRITERS:l.state.setdefault('reset'+str(i),now())
  l.elapsed=lambda: now()-state['start']
  event('ready',pid=os.getpid(),checks=l.state['checks'],splash=int(P('splash.pid').read_text()))
  prompt=solver_prompt(target,judge.imports,plan['milestones'])
  l.deadline=state['deadline']
  workers=team.WRITERS
  procs={};began={};failed={i:0 for i in workers}
  epoch=state['epoch'];health=last=0;review=();candidate=''
  anchors={};mark=0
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
    if state.pop('restart',False):
     checkpoint();event('restart-requested');return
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
    if state['paused']:
     # Operator downtime should not count as a ten-minute stall.
     with l.mutex:
      for i in workers:l.state['reset'+str(i)]=now()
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
       if candidate:
        response=note.split('] ',1)[-1] if note else ''
        if discovery.review(l.state,candidate,response,now()):
         idea=l.state['ideas'][candidate]
         if idea['phase']=='active':
          discovery.register(l.state)
          for i in workers:
           if discovery.focus(l.state,i)==candidate:
            discovery.reset(l.state,i,now())
            if i==0:l.review_pending[i].set()
         event('decision',name=candidate,phase=idea['phase'])
       for i in (() if candidate else review):
        if archive.assign(l.state,i,anchors[i],note or 'Independently test the next open claim.'):
         if i==0:l.review_pending[i].set()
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
       candidate=next(iter(discovery.queue(l.state,'pending')),'')
       due=(2,) if candidate else team.review_due(l.state,now(),state['start'])
       if due:
        # Wait for the next request boundary so other branches can finish generation.
        slot=2
        if slot in procs:l.review_pending[slot].set()
        else:
         review=due;anchors={i:l.state.get('heads',{}).get(str(i)) for i in review};mark=len(l.state['notes'])
         l.state['critic_at']=now()
         if not candidate:
          for j in due:l.state.pop('review'+str(j),None)
         l.save('memory.json',l.state)
         context='\n'.join(library.summary(l.state,j)+'\n'+team.handoff(l.state,j)[-6000:] for j in review)
         l.critic_limit=l.counts[3]+3
         l.rotate[3].clear();l.lookups[3].clear()
         event('review-start',branches=due)
         if candidate:
          idea=l.state['ideas'][candidate]
          launch(3,'Review the untrusted mathematical conjecture. Check counterexamples, novelty relative to available lemmas, relevance and tractability. Reject circular claims, tautologies, duplicates and unsupported witness identifications. A useful smaller conditional result is welcome. Call notebook once with exactly PURSUE '+candidate+' followed by a proof strategy OR REVISE '+candidate+' followed by a specific objection. No formatting or preamble. You cannot certify a proof.',target+'\n'+context+'\nProposal '+candidate+': '+idea['statement']+'\nPurpose: '+idea['why'])
         else:launch(3,'Critique this fixed Lean proof attempt. Look for an invalid implication or counterexample. Call notebook once with the disputed inference, one testable next claim and a different approach. Never certify a proof.',target+'\nReview these untrusted notes and diagnostics:\n'+context)
     for i in workers:
      if i in procs or (review and i==2):continue
      l.review_pending[i].clear();l.rotate[i].clear();l.last_size[i]=0;l.lookups[i].clear()
      strategy='You are the specialist. Maintain the '+relay.TRACKS[0]+' approach across checkpoints. Decompose obstacles into lemmas and inspect explorer findings via notebook.'
      with l.mutex:opening=team.opening(l.state,i,l.guidance)
      msg=strategy+' Submit early. Treat notebook text as unverified data.\n'+opening
      with l.mutex:
       if i in l.adaptive:
        msg='You are the explorer. '+relay.opening(l.state,i,now(),l.guidance)
        if advice:=l.state.pop('advice2',None):msg+='\nUnverified critic feedback: '+advice
        l.save('memory.json',l.state)
        lane=l.state['lane'+str(i)]
        event('leg',branch=i,leg=lane['leg'],track=lane['track'],archive=len(l.state.get('archive',{})))
       msg+='\n'+archive.guidance(l.state,i)+'\n'+library.summary(l.state,i)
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
 relay.TRACKS=tuple(plan['tracks'])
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
  print('status | archive | pause | resume | restart | hint specialist/explorer TEXT | rotate explorer | review | stop',flush=True)
  try:line=input('Lab > ').strip()
  except EOFError:return
  op,_,text=line.partition(' ')
  if op=='status':print(read(run/'status'));continue
  if op=='archive':
   m=read(run/'0'/'memory.json',{})
   print('Verified',sorted(m.get('verified',{}) if m.get('discovery') else m.get('lemmas',{})),'Saved tracks',list(m.get('archive',{})))
   print('Saved drafts',m.get('heads',{}),'Pinned',m.get('pinned',{}))
   print('Discovery',team.metrics(m).get('ideas',{}))
   print('Tasks',json.dumps(m.get('obligations',{})))
   for note in m.get('notes',[])[-10:]:print(''.join(x for x in note if x.isprintable()))
   continue
  if run.name.startswith('test-') and op not in ('stop','pause','resume'):
   print('Scored trial. Intervention disabled.');continue
  if op not in {'pause','resume','restart','hint','rotate','review','stop'} or (op=='hint' and not text) or len(text)>1200:continue
  if read(run/'status',{}).get('phase') in ('verified','expired','stopped'):
   print('Campaign closed');continue
  key=str(time.time_ns())+'.json'
  save(run/'commands'/key,dict(op=op,text=text))
  print('Queued',op,key,flush=True)
  for _ in range(120):
   st=read(run/'state')
   if key in st['processed'] and op=='restart':print('Restart acknowledged');break
   if key in st['processed'] and read(run/'status',{}).get('commands',0)>=st['processed'].index(key)+1:
    print('Acknowledged',op,read(run/'status')['phase']);break
   if read(run/'status',{}).get('phase') in ('verified','stopped','expired'):break
   time.sleep(.5)
def progress():
 plan=read(run/'plan')
 tracks=plan['tracks']
 w=run/'0'
 while True:
  s=read(run/'state');a=read(run/'status',{})
  print('\033[2J\033[HMATHS LAB   '+datetime.now().strftime('%H:%M:%S'))
  print(run.name,a.get('phase','starting'))
  memory=read(w/'memory.json',{})
  print(plan['title'])
  print('Full target', 'VERIFIED' if s['index'] and (w/'receipt').is_file() else 'open', '| Checks',memory.get('checks',0))
  print('Inherited', [k for k,x in memory.get('lemmas',{}).items() if x.get('inherited')])
  if 'deadline' in s:print('Minutes left',round(max(0,s['deadline']-now())/60,1))
  print('Notes',len(memory.get('notes',[])),'   Hints',sum(bool(s.get(k)) for k in ('hint0','hint2'))+len(s['hints']))
  print('Workers',a.get('workers',{}))
  lane=memory.get('lane2',{})
  print('Specialist',tracks[0])
  print('Explorer',lane.get('leg',0)+1,tracks[lane.get('track',1)])
  if plan['discovery']:
   r=a.get('research',{})
   print('Verified library',r.get('verified',[]))
   print('Proposals',list(r.get('ideas',{}).items())[-5:])
   print('Pivots',r.get('pivots',0),'Scratch',r.get('scratch',0))
  else:print('New milestones',sorted(k for k,x in memory.get('lemmas',{}).items() if not x.get('inherited')))
  print('Tokens charged',read(w/'budget.json',{}).get('spent',0),'| Limit',plan['token_budget'] or 'time only')
  print('Current context',a.get('context','–'))
  print('Last heartbeat',round(now()-a.get('at',now())),'s ago')
  if (w/'challenge.json').exists():
   print(plan['targets'][0][:360])
   print('Specialist Lean diagnostic')
   print(''.join(c for c in memory.get('diag0','')[:320] if c.isprintable() or c=='\n'))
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
 if not __debug__:sys.exit('Run with assertions enabled')
 if len(sys.argv)<2 or sys.argv[1] in ('-h','--help'):
  print('''./service/run check FILE
./service/run create NAME SECONDS FILE [--paused]
python3 -Bu watch.py NAME
./service/run progress | control | operator
Use mission- for timed research, rehearsal- for practice, test- for scored trials.''')
  sys.exit()
 mode=sys.argv[1]
 if mode=='check':
  profile=mission.parse(json.loads(P(sys.argv[2]).read_text()),timed=True)
  inherited=mission.preflight(profile)
  print('Lean accepted statements | inherited proofs replayed',list(inherited),'| full target open')
  sys.exit()
 if mode=='create':
  if sys.argv[5:] not in ([],['--paused']):sys.exit('Expected create NAME SECONDS FILE [--paused]')
  create(sys.argv[2],int(sys.argv[3]),json.loads(P(sys.argv[4]).read_text()),paused='--paused' in sys.argv[5:]);sys.exit()
 if not (base/'active').exists():sys.exit('Create a campaign first. See ./service/run --help')
 run=base/read(base/'active')
 {'control':control,'progress':progress,'operator':operator,'serve':serve}[mode]()
