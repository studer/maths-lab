"""All state mutations run under the gateway mutex."""
import re

CAP = 300000
ARMS = ('hybrid',)
def reserve(budget,i,want,cap=CAP):
    key=str(i)
    if key in budget['pending']: raise RuntimeError('duplicate branch request')
    available=want if cap is None else cap-budget['spent']-sum(budget['pending'].values())
    if available<=0:return 0
    limit=min(available,want)
    budget['pending'][key]=limit
    return limit

def settle(budget,i,usage):
    cap=budget['pending'][str(i)]
    if not 0<usage<=cap:raise RuntimeError('invalid Splash usage')
    del budget['pending'][str(i)]
    budget['spent']+=usage

def observe(state,i,body,diag,at):
    # A diagnostic is a search heuristic only. It never awards proof credit.
    lane=state.setdefault('lane'+str(i),dict(leg=0,since=at,last=at,track=i//2))
    errors=diag.count('error:')
    score=[int('unsolved goals' in diag and errors==1),-max(errors,1)]
    if errors and score>lane.get('score',[-1,0]) and len(body)<=32000:
        lane.update(score=score,last=at)
    sig=re.sub(r'\d+','#',diag.split('\n')[0])[:160]
    lane['repeat']=lane.get('repeat',0)+1 if sig==lane.get('sig') else 1
    lane['sig']=sig

def due(state,i,at):
    lane=state['lane'+str(i)]
    if at-lane['since']<120:return ''
    if lane.get('repeat',0)>=4:return 'repeated diagnostic'
    if at-lane['last']>=600:return 'no diagnostic improvement'
    return ''

GRAPH_TRACKS=('local neighbourhoods and constructive extensions','global double counting and degree constraints','contradiction via extremal subgraphs')
TRACKS=GRAPH_TRACKS

def opening(state,i,at,guidance):
    key='lane'+str(i)
    lane=state.setdefault(key,dict(leg=0,since=at,last=at,track=i//2))
    archive=state.setdefault('archive',{})
    if lane.pop('reset',''):
        previous=lane['track']
        archive[str(previous)]={'draft':state.get('body'+str(i),''),'diag':state.get('diag'+str(i),''),'at':at,'branch':i}
        other=0 if i==2 else state.get('lane2',{}).get('track')
        nxt=next((previous+j)%3 for j in (1,2) if (previous+j)%3!=other)
        lane=state[key]=dict(leg=lane['leg']+1,since=at,last=at,track=nxt)
        data=archive.get(str(nxt),{})
        if 'verified' in state:
            from archive import blocked
            if blocked(state,i,'full',data.get('draft','')):data={}
        state['body'+str(i)]=data.get('draft','')
        state['diag'+str(i)]=data.get('diag','')
    msg='Explore '+TRACKS[lane['track']]+'. Reassess independently. Submit early. Drafts and notes are unverified.\n'
    return msg+state.get('body'+str(i),'')[:32000]+'\n'+state.get('diag'+str(i),'')[:1600]+'\n'+'\n'.join(state['notes'][-3:])+'\n'+guidance

def milestone(target,size):
    suffix='G.IsNIndepSet 8 s'
    if size not in ('6','7') or not target.endswith(suffix):raise ValueError('invalid milestone')
    return target[:-len(suffix)]+'G.IsNIndepSet '+size+' s'

def library(state):
    return '\n'.join('Lean replayed '+n+': '+x.get('statement','')+'\n'+x['body'] for n,x in sorted(state.get('lemmas',{}).items()))
