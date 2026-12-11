"""Collect installed dependency license texts, preserving upstream attribution."""
import importlib.metadata
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
records = []

def license_files(directory):
    return sorted(path for path in directory.iterdir() if path.is_file() and re.match(r'^(licen[cs]e|copying|notice|copyright)(\.|$|-)', path.name, re.I))

for path in sorted((ROOT/'frontend/node_modules').rglob('package.json')):
    try:
        metadata = json.loads(path.read_text(encoding='utf-8'))
    except (ValueError, OSError):
        continue
    if not metadata.get('name') or not metadata.get('version'):
        continue
    files = license_files(path.parent)
    # Platform packages are built from the corresponding upstream project.
    if not files and metadata['name'].startswith('@esbuild/'):
        files = license_files(ROOT/'frontend/node_modules/esbuild')
    if not files and metadata['name'].startswith('@napi-rs/canvas-'):
        files = license_files(ROOT/'frontend/node_modules/@napi-rs/canvas')
    records.append({'ecosystem': 'npm', 'name': metadata['name'], 'version': metadata['version'],
                    'license': metadata.get('license', 'Not declared in package.json'),
                    'texts': [{'file': file.name, 'text': file.read_text(encoding='utf-8', errors='replace')} for file in files]})

for distribution in sorted(importlib.metadata.distributions(), key=lambda item: item.metadata['Name'].lower()):
    metadata = distribution.metadata
    files = [file for file in distribution.files or [] if '.dist-info' in str(file) and
             ('/licenses/' in str(file).replace('\\', '/') or re.match(r'^(licen[cs]e|copying|notice|copyright)(\.|$|-)', Path(file).name, re.I))]
    texts = []
    for file in files:
        located = Path(distribution.locate_file(file))
        if located.is_file():
            texts.append({'file': Path(file).name, 'text': located.read_text(encoding='utf-8', errors='replace')})
    records.append({'ecosystem': 'python', 'name': metadata['Name'], 'version': distribution.version,
                    'license': metadata.get('License-Expression') or metadata.get('License') or 'See bundled license text', 'texts': texts})

# Some packages repeat metadata inside build output. Keep one notice per name/version/ecosystem.
unique = {(record['ecosystem'], record['name'], record['version']): record for record in records}
records = sorted(unique.values(), key=lambda item: (item['ecosystem'], item['name'].lower()))
intro = '''THIRD-PARTY NOTICES — Bill to Form
Generated from the locally installed npm/Python distributions on 2026-12-11.
Includes development dependencies as well as application dependencies.
Original license texts and copyright notices below remain unchanged.
License identifiers are informational; full upstream terms control.
This inventory does not include operating-system/container base-image packages.
Review the resolved dependencies and container inventory before distribution of an image.
\n'''
parts = [intro]
for record in records:
    parts.append('\n'+'='*78+'\n'+f"{record['ecosystem']}: {record['name']} {record['version']}\nDeclared license: {record['license']}\n")
    for entry in record['texts']:
        parts.append(f"\n--- {entry['file']} ---\n{entry['text']}\n")
    if not record['texts']:
        parts.append('\nNo standalone license file found in the installed distribution; verify upstream before redistribution.\n')
(ROOT/'THIRD_PARTY_NOTICES.txt').write_text(''.join(parts), encoding='utf-8')
(ROOT/'docs/dependency-licenses.json').write_text(json.dumps([{key: value for key, value in record.items() if key != 'texts'} | {'license_files': [entry['file'] for entry in record['texts']]} for record in records], ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'packages': len(records), 'missing_license_text': [record['name'] for record in records if not record['texts']]}))
