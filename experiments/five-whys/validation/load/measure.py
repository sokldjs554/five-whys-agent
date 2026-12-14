"""Use the published V16 definitions and extend the profile allowlist to the full 3 x 3."""
from pathlib import Path
import sys
p=Path(__file__).resolve().parents[2]/'analyze.py'
s=p.read_text()
assert s.count("'ABCDE'")==2 and '--verify' not in sys.argv
exec(compile(s.replace("'ABCDE'","'ABCDEFGHI'"),str(p),'exec'))
