"""Fixed-target Lean judge. Imports, command boundaries and axioms are controlled by the host."""
import json, re, subprocess, textwrap
from pathlib import Path
import verifier as v
goals=json.loads(Path('challenge.json').read_text()) if Path('challenge.json').exists() else {}
imports='import Mathlib.Analysis.InnerProductSpace.PiL2\nimport Mathlib.Data.Finset.Powerset\n'+v.mini_imports.replace('open BigOperators Real Nat Topology Rat','open BigOperators')+'open Finset\n'
imports='import Mathlib.Combinatorics.SimpleGraph.Clique\n'+imports+'open SimpleGraph\nopen scoped Classical\n'
def extract(text):
    t=text.strip()
    if t.startswith('{'):
        try:
            obj=json.loads(t)
            t=next((obj[k] for k in ['corrected_proof','proof','lean','code'] if isinstance(obj.get(k),str)),t)
        except (ValueError,AttributeError): pass
    tick=chr(96)
    blocks=re.findall(tick+'{3}(?:lean4?|tactic)?[ \\t]*\\n(.*?)(?:'+tick+'{3}|\\Z)',t,re.S|re.I)
    if blocks:t=blocks[-1]
    t=t.strip().strip(tick).strip()
    if re.match(r'(?:import|theorem|example|open|lemma)\b',t):
        mt=re.search(r'(?ms)^\s*(?:example|theorem|lemma)\b.*?:=\s*by\b',t)
        if mt:t=t[mt.end():]
    t=re.sub(r'^by\b','',t)
    t=textwrap.dedent(t.strip('\n')).strip()
    if '\n' in t and re.match(r'^(intro|intros|classical|simp|let|have|use|obtain|rcases|unfold|rw|refine)\b',t):
        first,rest=t.split('\n',1)
        if not first.endswith(('by','=>',':=',',')) and textwrap.dedent(rest)!=rest:
            t=first+'\n'+textwrap.dedent(rest)
    return '\n'.join(line.split('--',1)[0].rstrip() for line in t.splitlines()).strip()
prelude=""
def source(k,t):
    return render(goals[k],t)

def render(claim,t):
    return imports+prelude+'theorem lab_target : '+claim+' := by\n'+textwrap.indent(t,'  ')+'\n#print axioms lab_target\n'
def rejection(t):
    if not t or len(t)>190000:return 'Empty or oversized proof. Return only tactic lines.'
    blocked=r'\b(?:sorry|admit|axioms?|unsafe|native_decide|run_tac|run_cmd|elab|import|theorem|lemma|instance|set_option|macro|syntax|def|example|opaque|command|initialize|extern|partial|implemented_by|sorryAx|IO|Lean|Meta|proof_wanted|set_option|notation|attribute|namespace|section|end|where_decl|evalTactic|ofReduceBool|ofReduceNat)\b|\b(?:exact|apply)\?'
    bad=re.search(blocked,t)
    if bad:
        line=t.count('\n',0,bad.start())+1
        return 'Forbidden declaration, placeholder or unsafe construct: '+bad[0]+f'\nBlocked at proof line {line}'
    malformed=re.search(r'(?m)/-|-/|["`\r\x00\u2028\u2029\x1b]|^\s*#',t)
    if malformed:
        line=t.count('\n',0,malformed.end())+1
        return f'Only tactic code is accepted. Remove prose, quotes, commands or block comments.\nBlocked at proof line {line}'
    return ''
def check(k,t):
    return check_statement(goals[k],t)

def check_statement(claim,t):
    if reason:=rejection(t):return False,reason
    try:
        p=subprocess.run(['/usr/bin/sandbox-exec','-p',v.profile,str(v.lean),'-j2','-M4096','--stdin'],input=render(claim,t),text=True,capture_output=True,env={'LEAN_PATH':v.library},cwd='/',timeout=100)
    except subprocess.TimeoutExpired:return False,'Lean time limit. Simplify expensive proof steps.'
    out=p.stdout+p.stderr
    ax=re.findall(r"^'lab_target' depends on axioms: \[(.*?)\]",out,re.M|re.S)
    clean=(len(ax)==1 and set(re.split(r',\s*',ax[0]))<={'propext','Classical.choice','Quot.sound'}) or "'lab_target' does not depend on any axioms" in out
    ok=not p.returncode and clean and 'sorry' not in out and 'error:' not in out
    offset=prelude.count("\n")+imports.count('\n')+claim.count('\n')+1
    out=re.sub(r'<stdin>:(\d+):',lambda m:'proof line '+str(max(0,int(m[1])-offset))+':',out)
    out=out.replace('proof line 0:', 'theorem header:')
    if not ok:
        err=re.search(r'(?m)^proof line \d+:\d+: error',out)
        if err:out=out[err.start():]
    return ok,out[:12000] or 'Lean rejected proof or axiom check'
