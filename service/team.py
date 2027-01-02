"""Called under the lab mutex. Store branch data in the existing atomic checkpoint."""
import hashlib, re
ROLES = ('researcher', 'operator', 'explorer', 'critic')
WRITERS = (0, 2)
def allowed(i, path):
    if i not in range(len(ROLES)): return False
    return (i==2 and path=='/conjecture') or path in ('/mathlib','/notebook','/v1/chat/completions') or (
        i in WRITERS and path in ('/lean_check','/lean_edit','/lean_lemma','/lean_scratch','/draft'))

def note(state, i, text):
    if i not in (*WRITERS,3): raise PermissionError('read-only')
    text = text.strip()[:1500]
    if not text: return False
    entry = '[' + ROLES[i] + ' | unverified] ' + text
    if entry in state['notes'][-20:]: return False
    state['notes'].append(entry)
    return True

def feedback(state, i, diagnostic, now):
    if i not in WRITERS: raise PermissionError('worker only')
    key = 'stall'+str(i)
    signature = re.sub(r'\d+', '#', diagnostic.strip().split('\n')[0])[:180]
    last, count, until = state.get(key, ('',0,0))
    count = count+1 if last==signature else 1
    redirect = count>=4 and now>=until
    state[key] = (signature, 0 if redirect else count, now+300 if redirect else until)
    if redirect: state['review'+str(i)] = signature
    return redirect

def review_due(state, now, start):
    last = state.get('critic_at',start)
    if now-last < 300 and 'critic_at' in state: return ()
    stalled = tuple(i for i in WRITERS if 'review'+str(i) in state)
    return stalled or (WRITERS if now-last>=1500 else ())

def handoff(state,i):
    if i not in WRITERS: raise PermissionError('worker only')
    body = state.get('body'+str(i),'')
    if len(body)>42000: body=body[:21000]+'\n[...truncated...]\n'+body[-21000:]
    return '\n'.join([*state['notes'][-6:],body,state.get('diag'+str(i),'')[:3500]])

def valid_receipt(receipt,target,proof):
    return all(receipt.get(key)==hashlib.sha256(value).hexdigest()
               for key,value in [('target',target.encode()),('proof',proof)])


def opening(state, i, guidance):
    parts=[handoff(state,i)]
    if review:=state.get('advice'+str(i)):
        parts.append('Unverified peer review, check independently: '+review)
    if guidance:
        parts.append('Latest operator guidance for this target. Skip any completed steps.\n'+guidance)
    return '\n'.join(parts)

def metrics(s):
    verified=s.get('verified',{})
    return dict(verified=list(verified),ideas={k:v['phase'] for k,v in s.get('ideas',{}).items()},
                **s.get('metrics',{}))
