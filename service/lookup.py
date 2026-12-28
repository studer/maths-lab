import functools,json,re,subprocess
import judge
import verifier as v

def lean(code):
 p=subprocess.run(['/usr/bin/sandbox-exec','-p',v.profile,str(v.lean),'-j2','-M4096','--stdin'],input=judge.imports+'open Lean Meta in\nrun_meta do\n'+code,text=True,capture_output=True,env={'LEAN_PATH':v.library},cwd='/',timeout=600)
 if p.returncode:raise RuntimeError((p.stdout+p.stderr)[-460:])
 return p.stdout.splitlines()

valid=re.compile(r"[^\W\d_][\w'.]{1,160}")
@functools.lru_cache(1)
def build_index():
 names=lean("""  let mut entries := #[]
  for (n, c) in (← getEnv).constants do
    if c.isTheorem && !n.isInternal then entries := entries.push n.toString
  IO.println (String.intercalate "\\n" entries.toList)
""")
 return {n for n in names if valid.fullmatch(n)}

@functools.lru_cache(256)
def signatures(names):
 assert all(n in index() and valid.fullmatch(n) for n in names)
 lines=lean("""  for s in """+json.dumps(names,ensure_ascii=False)+""" do
    let some c := (← getEnv).find? s.toName | continue
    IO.println (s ++ " : " ++ (← ppExpr c.type).pretty 8000)
""")
 return '\n'.join(line[:1400] for line in lines if line.partition(' : ')[0] in names)

@functools.lru_cache(512)
def query(text):
 names=index()
 parts=list(dict.fromkeys(s.strip(".") for s in re.findall(r"[\w'.]+",text[:512]) if len(s)>1))
 exact=[s for s in parts if s in names]
 if exact:
  ans=signatures(tuple(exact[:6]))
  if ans:return ans[:5600]
 terms=[s.lower() for s in parts if len(s)>=3][:5]
 hits=sorted((n for n in names if terms and all(s in n.lower() for s in terms)),key=lambda n:(len(n),n))[:10]
 if hits:return 'Matching theorem names (ask for an exact signature): '+', '.join(hits)
 return 'No matching theorem in the target imports. Try a shorter name fragment or check a proof step with lean_check.'

from pathlib import Path
file=Path(__file__).with_name('names.txt')
@functools.lru_cache(1)
def index():
 return set(file.read_text().splitlines())

if __name__=='__main__':
 names=build_index()
 assert len(names)>5000 and 'Nat.add_comm' in names
 file.write_text('\n'.join(sorted(names)))
 print(len(names))
