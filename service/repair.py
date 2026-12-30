import re,textwrap
def issue(log):
 return [int(x) for x in re.findall(r'(?m)^proof line (\d+):\d+: error',log)]
def plan(mem,base,target):
 b=mem.get('anchor')
 if not b or mem.get('stall',0)>=5:
  if b:mem.update(stall=0,anchor=None)
  return base,False
 lines=b['body'].splitlines()
 diag=b['feedback']
 i=issue(diag)[0]
 excerpt='\n'.join(f'{j}|{x}' for j,x in enumerate(lines,1))
 tail='\n'.join(mem.get('misses',[])[-2:])
 return f"""Repair a Lean 4 tactic body. Fix the earliest error with the smallest sound edit. Preserve successful work. Respond promptly, only ONE contiguous edit. First line REPLACE start end using inclusive 1-based line numbers. Then unnumbered Lean lines. The first replacement line is automatically indented like the original start line. Keep relative indentation. No fences, sorry, set_option, declarations or prose. Use current Mathlib syntax. If necessary replace a whole local have. Do not return the entire proof.
TARGET
{target}
CURRENT BODY
{excerpt}
LEAN near line {i}
{diag[:3800]}
{diag[-900:] if len(diag)>3800 else ''}
Prior unsuccessful edits and errors
{tail}""",True
def edit(raw,body):
 t=raw.strip().strip(chr(96)).strip()
 m=re.search(r'(?im)^REPLACE\s+(\d+)\s+(\d+)\s*?\n',t)
 if not m:return None
 l,r=map(int,m.groups());lines=body.splitlines()
 if not 1<=l<=r<=len(lines):return None
 pad=re.match(r' *',lines[l-1])[0]
 rep=textwrap.dedent(t[m.end():].strip('\n')).splitlines()
 return '\n'.join(lines[:l-1]+[pad+x for x in rep]+lines[r:])
def remember(mem,a,patch,raw):
 errors=issue(a['feedback'])
 old=mem.get('anchor')
 if errors and (not old or (errors[0],-len(errors))>(issue(old['feedback'])[0],-len(issue(old['feedback'])))):
  mem.update(anchor=dict(body=a['body'],feedback=a['feedback']),stall=0,misses=[])
 elif patch:
  mem['stall']=mem.get('stall',0)+1
  mem['misses']=(mem.get('misses',[])+[raw[:500]+'\n'+a['feedback'][:450]])[-2:]

def guide(body,diag,duplicate=False):
 # All positions refer to the normalized body stored for this branch.
 lines=body.splitlines() or ['']
 positions=[i for i in issue(diag) if 1<=i<=len(lines)]
 if diag.startswith(('Forbidden','Only tactic code')) and (match:=re.search(r'\nBlocked at proof line (\d{1,6})',diag)):
  positions=[int(match[1])] if int(match[1])<=len(lines) else []
 at=min(positions,default=len(lines))
 if duplicate:
  advice='Already tried. Change the failed inference or isolate a smaller claim before retrying.'
 elif diag.startswith('Only tactic code'):
  advice='Use plain tactics only. Remove comments, prose and commands from the marked block.'
 elif diag.startswith('Forbidden'):
  advice='Remove the forbidden step. Use mathlib to look up a fact or prove it locally with have. To inspect a goal, submit the prefix alone.'
 elif 'type mismatch' in diag.lower():
  advice='Compare the actual and expected types. Check argument order and coercions. Use mathlib for the exact signature if needed.'
 elif 'unsolved goals' in diag and not positions:
  advice='The goal is still open. Keep the valid steps and extend the final block to prove the displayed goal.'
 elif 'unknown' in diag.lower():
  advice='Check local names. Look up an imported declaration with mathlib before relying on it.'
 else:
  advice='Check the hypotheses needed by this tactic. Replace the failed step with a justified intermediate fact.'
 if not body.strip() or len(body)>190000:
  return 'Use lean_check with a complete, bounded tactic body.'
 if not positions and 'unsolved goals' not in diag:
  return advice+' Use lean_check for a revised body.'
 excerpt='\n'.join(f'{n}|{lines[n-1][:180]}' for n in range(max(1,at-2),min(len(lines),at+2)+1))
 return (f'{advice}\nUse lean_edit on this draft. First line REPLACE {at} {at} '
         '(adjust range as needed), then unnumbered replacement lines. Preserve surrounding steps.\n'+excerpt)
