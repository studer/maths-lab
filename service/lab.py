import relay
import team
from pathlib import Path as P
import os,json,time,secrets,shutil
import engine,bench,judge,repair,threading,signal,http.server,urllib.error,hashlib,concurrent.futures as cf
import lookup
def handoff(i):
 with mutex:return team.handoff(state,i)
def fail(message):
 if not won.is_set() and elapsed()<duration:
  failures.append(message)
  log('faults',dict(reason=message,sec=elapsed()))
  print('FAULT',message,flush=True)
  won.set()
def search(text,i):
 q=' '.join(text.split())[:512]
 with mutex:
  if q in lookups[i] or len(lookups[i])>=3:
   if i in team.WRITERS:
    key='blocked_lookup'+str(i)
    state[key]=state.get(key,0)+1
    if state[key]>=6:
     state[key]=0
     state['submit'+str(i)]=True
     save('memory.json',state)
     log('lookup_stalls',dict(branch=i,sec=elapsed()))
     rotate[i].set()
   return 'Lookup unavailable. Submit a proof step to lean_check before another lookup.'
  lookups[i].add(q)
 ans=lookup.query(q)
 log('lookup',dict(branch=i,kind='missing' if ans.startswith('No matching') else 'suggestions' if ans.startswith('Matching') else 'signature',sec=elapsed()))
 return ans
m=os.environ['PLAYER'];cc=int(os.environ['CC']);effort=os.environ['EFFORT'];clock=time.monotonic
Path=P
Path(m).mkdir(exist_ok=True)
hold=threading.Event()
guidance=''
def save(name,x):
 p=P(name);tmp=p.with_suffix('.tmp')
 with tmp.open('w') as f:
  json.dump(x,f);f.flush();os.fsync(f.fileno())
 if p.exists():shutil.copyfile(p,p.with_suffix('.previous'))
 os.replace(tmp,p)
def read(name,default):return json.loads(P(name).read_text()) if P(name).exists() else default
def log(name,x):
 with open(name+'.jsonl','a') as f:print(json.dumps(x),file=f)
adaptive={2}
scored=True
budget_lock=threading.Condition()
exhausted=threading.Event()
budget=read('budget.json',{'spent':0,'pending':{}})
if budget['pending']:
 # Lost stream on crash. Never refund an unknown amount.
 budget['uncertain']=budget.get('uncertain',0)+sum(budget['pending'].values())
 budget['spent']+=sum(budget['pending'].values())
 budget['pending'].clear()
 save('budget.json',budget)
token_budget=relay.CAP
milestones={}
def lemma(text,i):
 size,_,body=text[6:].partition('\n')
 if not milestones:return 'No milestones for this target.'
 if size not in milestones or not body or len(body)>8000:return 'Use LEMMA <name>, newline, then up to 8000 characters of tactics. Names: '+', '.join(milestones)
 with mutex:
  if size in state.get('lemmas',{}):return relay.library(state)
  claim=milestones[size]
  body=judge.extract(body)
  key='size'+size
  judge.goals[key]=claim
  try:
   ok,diag=judge.check(key,body)
   if ok:ok,diag=judge.check(key,body)
  finally:del judge.goals[key]
  if time.time()>deadline:return 'Out of time'
  log('lemmas',dict(branch=i,sec=elapsed(),size=size,body=body,ok=ok,diag=diag[:500]))
  if not ok:return diag[:2000]
  state.setdefault('lemmas',{})[size]=dict(body=body,statement=claim,branch=i,sec=elapsed(),sha=hashlib.sha256(claim.encode()).hexdigest())
  if i in adaptive:state['lane'+str(i)].update(last=time.time(),repeat=0)
  save('memory.json',state)
  return 'Auxiliary lemma verified. Continue to prove the full target.'
def failed_step(i,diag):
 if i in adaptive:
  relay.observe(state,i,state['body'+str(i)],diag,time.time())
  return
 if len(servers)==4 and team.feedback(state,i,diag,time.time()):
  # Keep the specialist in session. The explorer lends its slot for review.
  log('stalls',dict(at=time.time(),branch=i,checks=state['checks']))
def check(text,i,edit=False):
 global state
 with mutex:
  if i not in team.WRITERS or won.is_set() or hold.is_set():return 'Trial closed.'
  if edit:
   text=repair.edit(text,state.get('body'+str(i),''))
   if not text:return 'Invalid edit. Supply the full body with lean_check.'
  lookups[i].clear()
  state.pop('blocked_lookup'+str(i),None)
  state.pop('submit'+str(i),None)
  body=judge.extract(text);h=hashlib.sha256(body.encode()).hexdigest()
  key=str(i)
  cached=h in state['seen']
  ok,diag=(False,state['seen'][h]) if cached else judge.check('full',body)
  if not ok:
   previous=state.get('body'+key,'')
   # A scratch submission rejected before compilation must not erase the editable draft.
   if judge.rejection(body) and previous and not judge.rejection(previous):
    failed_step(i,diag)
    save('memory.json',state)
    log('rejections',dict(branch=i,edit=edit,sec=elapsed(),reason=diag[:250]))
    return diag+'\nRejected before Lean. Your previous draft is still editable. Previous feedback:\n'+state.get('diag'+key,'')
  state['body'+key]=body
  if cached:
   state['diag'+key]=repair.guide(body,diag,True)+'\n'+diag
   failed_step(i,diag);save('memory.json',state)
   return state['diag'+key]
  if ok:
   ok,diag=judge.check('full',body)
   if not ok:fail('Inconsistent verifier replay');return 'Trial closed.'
  t=elapsed()
  if t>duration or time.time()>deadline:return 'Out of time'
  feedback=diag if ok else repair.guide(body,diag)+'\n'+diag[:5200]+'\n'+diag[5200:][-900:]
  state['diag'+str(i)]=feedback
  state['checks']+=1
  log('checks',dict(at=time.time(),sec=t,branch=i,body=body,feedback=diag,ok=ok,edit=edit))
  if ok:
   path=P(m)/'full-1.lean'
   tmp=path.with_suffix('.pending')
   with tmp.open('w') as out:
    out.write(judge.source('full',body));out.flush();os.fsync(out.fileno())
   os.replace(tmp,path)
   state['winner']=i
   state['solved']=t
  else:
   state['seen'][h]=diag[:550];failed_step(i,diag)
  save('memory.json',state)
  print('Lean',i,state['checks'],ok,round(t,1),flush=True)
  if ok:won.set();return 'VERIFIED. Stop now.'
  return feedback
class Handler(http.server.BaseHTTPRequestHandler):
 def do_GET(self):self.reply(json.dumps(dict(object="list",data=[dict(id="lab",object="model",context_length=262144)])))
 def log_message(self,*args):pass
 def reply(self,text,code=200):
  self.send_response(code);self.end_headers();self.wfile.write(text.encode())
 def do_POST(self):
  if self.headers.get('Authorization')!='Bearer '+self.server.key:return self.reply('Denied',403)
  i=self.server.i
  if not team.allowed(i,self.path):return self.reply('Read only',403)
  if i!=1 and (hold.is_set() or rotate[i].is_set()):return self.reply('Paused',409)
  try:
   size=int(self.headers.get('content-length','0'));assert 0<size<8000000
   d=json.loads(self.rfile.read(size))
   if self.path=='/v1/chat/completions':return self.chat(d,i)
   text=d['text'];assert isinstance(text,str)
   log('tools',dict(tool=self.path,i=i,sec=elapsed()))
   if self.path in ['/lean_check','/lean_edit']:a=check(text,i,self.path=='/lean_edit')
   elif self.path=='/mathlib':a=search(text,i)
   elif self.path=='/notebook' and text.startswith('LEMMA ') and i in team.WRITERS:a=lemma(text,i)
   elif self.path=='/notebook':
    with mutex:
     if text.strip() and i==1:return self.reply('Use the Control tab to send guidance.')
     if text.strip() and team.note(state,i,text):
      save('memory.json',state)
      if i==3:rotate[i].set()
     a='\n'.join(state['notes'][-10:]) or 'No notes yet.'
     a+='\n'+relay.library(state)
   else:return self.reply('Unknown',404)
   self.reply(a)
  except (ConnectionError,BrokenPipeError):pass
  except Exception as e:
   if i in team.WRITERS:fail('Gateway '+self.path+' '+type(e).__name__)
   print('Gateway',self.path,type(e),str(e)[:160],flush=True);self.reply('Request failed',500)
 def chat(self,d,i):
  allow={'lean_check','lean_edit','mathlib','notebook'}
  if i==1:allow={'notebook','mathlib','goal_set','goal_get','goal_update'}
  if i==3:allow={"notebook","mathlib"}
  if not all(t['function']['name'] in allow for t in d.get('tools',[])):return self.reply('Tool rejected',403)
  if i in team.WRITERS and (hold.is_set() or won.is_set()):return self.reply('On hold',409)
  if i in team.WRITERS and (last_size[i]>=threshold or review_pending[i].is_set()):
   rotate[i].set();return self.reply('Checkpoint',409)
  if failures or elapsed()>=duration:return self.reply('Trial ended',409)
  if i==1 and scored:return self.reply('No operator inference in scored trials',403)
  if i in adaptive:
   with mutex:
    reason=relay.due(state,i,time.time())
    if reason:
     log('resets',dict(branch=i,reason=reason,sec=elapsed()))
     state['review2']=reason
     state['lane2']['reset']=reason
     save('memory.json',state)
     rotate[i].set()
     return self.reply('Relay boundary',409)
  with mutex:
   j=counts[i];counts[i]+=1;seed=seed0+5*j+i
   save('seeds.json',counts)
   if i==3 and j>=critic_limit:return self.reply('Review complete',409)
  patch=any(x.get('role')=='tool' and ('proof line' in str(x) or 'Use lean_edit on this draft' in str(x)) for x in d['messages'][-2:]) and m not in ['kldq','bleu']
  cap=probe_cap or (16384 if not state.get('body'+str(i)) else 32768 if patch else 65536)
  cap=min(cap,max(4096,262144-last_size[i]-8192))
  data=dict(model=model,messages=d['messages'],seed=seed,temperature=1.0 if m in ['sushi','stq'] else [.6,.4,.7,.5][j%4],reasoning_effort=effort,max_tokens=cap,stream=True,stream_options={'include_usage':True})
  if d.get('tools'):data['tools']=d['tools']
  if m in ['sushi','stq']:data.update(top_p=1.,min_p=.005)
  elif m in ['bleu','mmlx']:data.update(thinking_budget=cap*3//4,chat_template_kwargs={'enable_thinking':True})
  else:data.update(thinking_token_budget=512 if probe_cap else 4096 if patch else [8192,12288,6144,16384][j%4] if m=='kldq' else 12288)
  if i==3:data.update(max_tokens=8192,thinking_token_budget=6144)
  with budget_lock:
   while True:
    if hold.is_set() or won.is_set() or time.time()>=deadline:return self.reply('Closed',409)
    if str(i) in budget['pending']:
     budget_lock.wait(.25)
     continue
    cap=relay.reserve(budget,i,data['max_tokens'],token_budget)
    if cap:break
    if not budget['pending']:
     exhausted.set()
     return self.reply('Budget exhausted',409)
    budget_lock.wait(.5)
   save('budget.json',budget)
  data['max_tokens']=cap
  data['thinking_token_budget']=min(data['thinking_token_budget'],max(0,cap-1))
  self.settled=False
  try:
   return self.stream(data,i,seed,cap)
  finally:
   with budget_lock:
    if not self.settled and str(i) in budget['pending']:
     budget['spent']+=budget['pending'].pop(str(i))
     budget['uncertain']=budget.get('uncertain',0)+cap
     save('budget.json',budget)
    budget_lock.notify_all()
 def stream(self,data,i,seed,cap):
  start=clock();u={};first=None
  try:f=bench.req('v1/chat/completions',data,3600)
  except urllib.error.HTTPError as e:
   if i in (1,3):return self.reply('Auxiliary request refused',e.code)
   fail('HTTP '+str(e.code))
   print('engine error',e.code,e.read(250));return self.reply('engine refused',e.code)
  with f:
   self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
   for line in f:
    if line.startswith(b'data:') and b'[DONE]' not in line:
     chunk=json.loads(line[5:])
     if chunk.get('error') or any(c.get('finish_reason')=='error' for c in chunk.get('choices',[])):
      if i in team.WRITERS:fail('stream error on branch '+str(i))
      return
     u=chunk.get('usage') or u
     if first is None and chunk.get('choices'):first=clock()-start
    self.wfile.write(line)
  tokens=u.get('completion_tokens',0)
  if i==3 and not tokens:return
  if not tokens or not u.get('prompt_tokens'):
   fail('empty generation on branch '+str(i));return
  with budget_lock:
   relay.settle(budget,i,tokens)
   self.settled=True
   save('budget.json',budget)
   budget_lock.notify_all()
  last_size[i]=(u.get('prompt_tokens') or 0)+tokens
  row=dict(seed=seed,branch=i,cap=cap,n=tokens,sec=clock()-start,start=start,ttft=first,prompt=u.get('prompt_tokens'),time=time.time())
  rows.append(row);log('calls',row);print('Maki',i,seed,tokens,round(row['sec'],2),flush=True)
deadline=float('inf')
critic_limit=0
def init(n,seconds,parallel=False):
 slots=4 if parallel else 2
 global lookups,failures,rotate,last_size,threshold,review_pending
 review_pending=[threading.Event() for _ in range(slots)]
 global mutex,won,counts,seed0,rows,state,servers,probe_cap,elapsed,duration
 failures=[];lookups=[set() for _ in range(slots)];rotate=[threading.Event() for _ in range(slots)];last_size=[0]*slots
 threshold=98304 if m=='sushi' else 131072 if cc==2 else 180224
 duration=seconds;start=clock();elapsed=lambda:clock()-start
 seed0=n;mutex=threading.Lock();won=threading.Event();state=read('memory.json',dict(checks=0,notes=[],seen={}))
 rows=[];counts=read('seeds.json',[0]*slots);assert len(counts)==slots;probe_cap=0;servers=[]
 for i in range(slots):
  srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);srv.i=i;srv.key=secrets.token_hex(24)
  threading.Thread(target=srv.serve_forever,daemon=True).start();servers.append(srv)
