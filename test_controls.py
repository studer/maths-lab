from pathlib import Path
from tempfile import TemporaryDirectory
import sys
sys.path.insert(0,str(Path(__file__).parent/'service'))
import supervisor as s
with TemporaryDirectory() as temp:
 for name in ['test-scored','rehearsal-offline']:
  s.run=Path(temp)/name
  queue=s.run/'commands'
  queue.mkdir(parents=True)
  s.state=dict(processed=[],hints=[],epoch=0)
  for i,(op,text) in enumerate([('hint','specialist one'),('hint','explorer two'),('rotate','explorer'),('review','')]):
   s.save(queue/(str(i)+'.json'),dict(op=op,text=text))
  s.controls()
  s.controls()
  state=s.read(s.run/'state')
  assert len(state['processed'])==4 and state['epoch']==0 and state['hints']==[]
  if name.startswith('test-'):assert set(state)=={'processed','hints','epoch'}
  else:
   assert state['hint0']=='one' and state['hint2']=='two'
   assert state['request_review'] and state['rotate_explorer']
print('Control scoping, idempotence and benchmark intervention guard passed')
