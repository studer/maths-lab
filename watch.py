#!/usr/bin/env python3
"""Run a named, finite campaign from a local host. No background installation."""
import fcntl, json, os, signal, subprocess as sp, sys, time
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
lock=open('recovery.lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
base=Path('campaigns')
def read(path):return json.loads(path.read_text())
name=sys.argv[1]
if not __debug__:sys.exit('Run with assertions enabled')
assert name.replace('-','').isalnum() and read(base/'active')==name
run=base/name
def state():return read(run/'state')
budget=read(run/'plan')['seconds']
assert 60<=budget<=604800
limit=min(time.time()+budget+120,state().get('deadline',float('inf'))+12)
if len(sys.argv)>2:limit=min(limit,float(sys.argv[2]))
for attempt in range(18):
 if time.time()>=limit or read(base/'active')!=name or state()['stopped']:break
 p=sp.Popen(['./service/run','serve'],start_new_session=True)
 print(time.ctime(),'Supervisor',p.pid,flush=True)
 try:
  while p.poll() is None:
   s=state()
   if 'deadline' in s:limit=min(limit,s['deadline']+12)
   if time.time()>=limit:break
   time.sleep(1)
 finally:
  try:
   os.killpg(p.pid,signal.SIGTERM)
   time.sleep(3)
   os.killpg(p.pid,signal.SIGKILL)
  except ProcessLookupError:pass
  p.wait()
 if p.returncode==0 or time.time()>=limit:break
 time.sleep(6)
print(time.ctime(),'Campaign ended')
