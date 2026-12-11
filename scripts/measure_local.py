"""Measure local HTTP transfer sizes and timings. No model/API-provider calls."""
import gzip
import json
import re
import statistics
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen

BASE = 'http://127.0.0.1:8000'

def get(path, compressed=True):
    started = perf_counter()
    request = Request(BASE+path, headers={'Accept-Encoding': 'gzip' if compressed else 'identity'})
    with urlopen(request, timeout=10) as response:
        data = response.read()
        encoding = response.headers.get('Content-Encoding', 'identity')
        return {'path': path, 'wire_bytes': len(data), 'encoding': encoding,
                'milliseconds': round((perf_counter()-started)*1000, 2),
                'cache_control': response.headers.get('Cache-Control'),
                'set_cookie': bool(response.headers.get('Set-Cookie'))}, gzip.decompress(data) if encoding == 'gzip' else data

html_measure, html = get('/')
assets = re.findall(r'(?:src|href)="(/assets/[^"\s]+\.(?:js|css))"', html.decode())
measurements = [html_measure]
for path in assets:
    compressed, _ = get(path)
    raw, _ = get(path, compressed=False)
    compressed['uncompressed_bytes'] = raw['wire_bytes']
    measurements.append(compressed)
timings = [get('/')[0]['milliseconds'] for _ in range(5)]
health = json.loads(get('/api/health')[1])
assert health['live_enabled'] is False, 'This check expects demo mode.'
report = {
    'checked_at': '2026-12-11', 'scope': 'Loopback HTTP only; not mobile network, CPU throttling, LCP, INP or model latency.',
    'initial_documents': measurements, 'initial_wire_bytes': sum(item['wire_bytes'] for item in measurements),
    'html_median_milliseconds_5_requests': statistics.median(timings),
    'initial_pdf_renderer_requested': any('pdf' in path.lower() for path in assets),
    'live_api_enabled': health['live_enabled'],
}
destination = Path(__file__).resolve().parents[1]/'docs/local-performance.json'
destination.write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report))
