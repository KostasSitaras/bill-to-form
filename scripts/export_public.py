"""Prepare an explicit, scanned allowlist for a public GitHub commit."""
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
files=['README.md','requirements.txt','pytest.ini','Dockerfile','compose.yaml','.dockerignore','.gitignore','.env.example','COPYRIGHT.txt','THIRD_PARTY_NOTICES.txt',
       'frontend/package.json','frontend/package-lock.json','frontend/index.html','frontend/tsconfig.json','frontend/vite.config.ts']
directories=['backend','frontend/src','frontend/scripts','frontend/public/demo','.github/workflows','evaluation','scripts','tests','docs','results/status']
extensions={'.py','.json','.tsx','.ts','.css','.md','.txt','.mjs','.svg','.yml'}
for directory in directories:
    files.extend(path.relative_to(ROOT).as_posix() for path in (ROOT/directory).rglob('*') if path.is_file() and path.suffix in extensions and '__pycache__' not in path.parts and path.name not in {'private_ground_truth.json','interview.txt'})
entries=[]
for name in sorted(set(files)):
    path=ROOT/name
    content=path.read_text(encoding='utf-8-sig')
    if re.search(r'\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}',content):
        raise SystemExit(f'Potential secret in {name}; export stopped.')
    entries.append({'path':name,'mode':'100644','type':'blob','content':content})
output=ROOT/'tmp/public-tree.json'
output.parent.mkdir(exist_ok=True)
output.write_text(json.dumps(entries,ensure_ascii=True),encoding='utf-8')
print(json.dumps({'files':len(entries),'output':str(output),'private_data_included':False},ensure_ascii=True))
