from service import relay as r
b={'spent':0,'pending':{}}
for _ in range(4):
 assert r.reserve(b,0,65536)==65536
 r.settle(b,0,65000)
assert r.reserve(b,2,32768)==32768 and r.reserve(b,3,8192)==7232
assert r.reserve(b,0,4096)==0
r.settle(b,3,2000)
assert r.reserve(b,0,4096)==4096
r.settle(b,0,4096)
r.settle(b,2,32768)
assert r.reserve(b,0,65536)==1136
r.settle(b,0,1136)
assert b['spent']==300000 and not r.reserve(b,0,1)
s={'notes':[],'body0':'specialist','body2':'counting'}
r.opening(s,2,0,'')
for j in range(1,7):
 t=700*j
 s['lane2']['reset']=r.due(s,2,t)
 text=r.opening(s,2,t,'')
 assert s['lane2']['track']==1+j%2 and s['body0']=='specialist'
 assert ('counting' in text)==(j%2==0)
assert len(s['archive'])==2
print('Hybrid role isolation, resumption and pooled budget passed')
