"""Exercise the full demo HTTP flow in a running local/container server."""
import json
import os
from urllib.request import Request, urlopen

BASE=os.getenv('SMOKE_BASE_URL','http://127.0.0.1:8000')
def get(path):
    with urlopen(BASE+path,timeout=10) as response:
        return response.read()
def post(path, value=None):
    data=json.dumps(value or {}).encode()
    with urlopen(Request(BASE+path,data=data,headers={'Content-Type':'application/json'}),timeout=10) as response:
        return json.load(response)
health=json.loads(get('/api/health'))
assert health['status']=='ok' and not health['live_enabled'] and not health['key_configured']
assert b'<html' in get('/')
samples=json.loads(get('/api/samples'))
assert len(samples)==3 and all(item['available'] for item in samples)
for sample in samples:
    result=post('/api/demo/'+sample['id'])
    assert result['mode']=='demo' and result['metrics'] is None
    values={key:result['extraction'][key]['value'] for key in ['full_name','address','postal_code','city','supply_number']}
    receipt=post('/api/submissions',dict(values,request_id=result['request_id'],confirmed=True))
    assert receipt['submission_id']
    assert post('/api/submissions',dict(values,request_id=result['request_id'],confirmed=True))['submission_id']==receipt['submission_id']
    assert get('/api/samples/'+sample['id']+'/file')
print('PASS: three demo documents, confirmed submissions, duplicate protection, live API disabled.')
