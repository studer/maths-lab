import concurrent.futures,json,os,signal,socket,subprocess,time,contextlib
from pathlib import Path
import bench

from time import monotonic as now
root=Path.cwd()
bench.URL='http://127.0.0.1:18080/'
def busy():
 for p in [8000,8001,8002,18080]:
  with socket.socket() as s:
   if s.connect_ex(('127.0.0.1',p))==0:return True
 return subprocess.run(['pgrep','-if','/omlx-cli serve|/engine/[s]plash|/oxil-server --model-dir|/sushi --serve'],stdout=subprocess.DEVNULL).returncode==0
def launch_command(m):
 model='nerkyor/Muse-Glimmer-1.5-30B-Coder393-EfficientThink:Q4_LynnStyle'
 paths=[Path(os.environ[x]).resolve(strict=True) for x in ('LAB_MODEL','LAB_DRAFT')]
 cmd=['splash','serve','--model',model,'--model-dir',str(paths[0]),'--draft-model',str(paths[1]),'--language-only','--offline','--host','127.0.0.1','--port','18080','--idle-release','off','--max-context','256K','--max-memory','auto','--kv-format','int8','--max-concurrent-requests','2','--persistent-cache','--max-cache-disk','64G','--cache-dir',str(root/'cache'/m),'--no-webui','--default-reasoning-effort','high','--activations','auto']
 return model,cmd

@contextlib.contextmanager
def server(m):
 if busy():raise RuntimeError('Existing inference process or port occupied')
 model,cmd=launch_command(m)
 env=dict(os.environ,SPLASH_API_KEY=bench.K,SPLASH_DATA_DIR=str(root/'splash-data'))
 with open(m+'/engine.log','a') as f:
  p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=env,start_new_session=False)
  Path('splash.pid').write_text(str(p.pid))
  watch=subprocess.Popen(['/bin/sh','-c','while ps -o rss= -p "$1" >> "$2"; do sleep 3; done','mem',str(p.pid),m+'/rss'],stderr=subprocess.DEVNULL)
  try:
   for _ in range(240):
    if p.poll()!=None:raise RuntimeError('engine startup failed '+m)
    try:
     if bench.get('ready')['status']=='ready':break
    except OSError:pass
    time.sleep(1)
   else:raise TimeoutError('startup')
   info=bench.get('v1/models')['data'][0]
   assert info['id']==model and info['context_length']==262144
   bench.save(Path(m)/'model.json',info)
   bench.req('v1/chat/completions',dict(model=model,messages=[dict(role='user',content='Say hello')],max_tokens=8,enable_thinking=False),90).read()
   bench.req('v1/chat/completions',dict(model=model,messages=[dict(role='user',content='Say hello'),dict(role='assistant',content='Hello'),dict(role='user',content='Lean reports an unknown tactic. Reply OK.')],max_tokens=8,enable_thinking=False),90).read()
   yield model
  finally:
   watch.terminate();watch.wait()
   if p.poll() is None:
    p.terminate()
    try:p.wait(30)
    except subprocess.TimeoutExpired:p.kill();p.wait()
