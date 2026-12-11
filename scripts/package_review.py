"""Create a local review ZIP from an explicit allowlist, without secrets or databases."""
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT/'output/bill-to-form-review.zip'
FILES = ['README.md', 'requirements.txt', 'pytest.ini', 'Dockerfile', 'compose.yaml', '.dockerignore', '.gitignore', '.env.example', 'COPYRIGHT.txt', 'THIRD_PARTY_NOTICES.txt',
         'frontend/package.json', 'frontend/package-lock.json', 'frontend/index.html', 'frontend/tsconfig.json', 'frontend/vite.config.ts']
DIRECTORIES = ['backend', 'frontend/src', 'frontend/scripts', 'frontend/public/demo', '.github/workflows', 'evaluation', 'scripts', 'tests', 'docs', 'results/status']

paths = [ROOT/name for name in FILES]
for directory in DIRECTORIES:
    paths.extend(path for path in (ROOT/directory).rglob('*') if path.is_file() and '__pycache__' not in path.parts and path.name != 'private_ground_truth.json' and path.suffix in {'.py', '.json', '.tsx', '.ts', '.css', '.md', '.txt', '.mjs', '.svg', '.yml'})
missing = [str(path.relative_to(ROOT)) for path in paths if not path.is_file()]
if missing:
    raise SystemExit(f'Missing expected files: {missing}')
OUTPUT.parent.mkdir(exist_ok=True)
with ZipFile(OUTPUT, 'w', compression=ZIP_DEFLATED) as archive:
    for path in sorted(set(paths)):
        archive.write(path, 'bill-to-form/'+path.relative_to(ROOT).as_posix())
with ZipFile(OUTPUT) as archive:
    assert archive.testzip() is None
    assert not any(name.endswith('/.env') or '/data/' in name or '/node_modules/' in name for name in archive.namelist())
print(json.dumps({'archive': str(OUTPUT), 'file_count': len(set(paths)), 'live_results_included': False}, ensure_ascii=True))
