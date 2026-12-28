"""Bind verification to the pinned local Lean and Mathlib build."""
import os
from pathlib import Path
workspace = (Path(__file__).resolve().parents[1]/'.lake').resolve()
lean = (workspace/'toolchain/bin/lean').resolve(strict=True)
library = os.pathsep.join(str(p.resolve()) for p in sorted((workspace/'packages').glob('*/.lake/build/lib/lean')))
if not library:
    raise RuntimeError('Build the pinned Mathlib environment first')
mini_imports = """import Mathlib.Analysis.SpecialFunctions.Trigonometric.Basic
import Mathlib.Analysis.SpecialFunctions.Log.Base
import Mathlib.Analysis.SpecialFunctions.Pow.Real
import Mathlib.Tactic
open BigOperators Real Nat Topology Rat
set_option autoImplicit false
set_option linter.unusedVariables false
"""
for p in [lean.parent.parent, workspace/'packages']:
    if any(c in str(p) for c in ['"',chr(92),chr(10),chr(13)]):
        raise ValueError('Unsupported path for sandbox profile')
profile = f"""(version 1)(allow default)(deny network* file-write* process-fork)
(deny file-read* (subpath "/Users") (subpath "/Volumes"))
(allow file-read-metadata)(allow file-read* (subpath "{lean.parent.parent}") (subpath "{workspace}/packages"))"""
