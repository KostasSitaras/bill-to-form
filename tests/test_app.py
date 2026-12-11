import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError
from pypdf import PdfWriter

from backend import extraction, storage
from backend.files import Document, InvalidDocument, validate_document
from backend.main import app
from backend import main
from backend.models import BillExtraction, Submission


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path/'test.sqlite3'))
    monkeypatch.setenv('ENABLE_LIVE_API', 'false')
    # Endpoint tests use synthetic documents, so a fresh clone needs no email attachments.
    monkeypatch.setattr(main, 'ROOT', tmp_path)
    for item in main.SAMPLES.values():
        (tmp_path/item['filename']).write_bytes(pdf())
    with TestClient(app) as client:
        yield client


def sample():
    return extraction.load_fixtures()[0]['expected_extraction']


def pdf(pages=1, encrypted=False):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(100, 100)
    if encrypted:
        writer.encrypt('secret')
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def submission(request_id):
    values = {key: value['value'] for key, value in sample().items() if isinstance(value, dict)}
    return dict(values, request_id=request_id, confirmed=True)


def test_disabled_live_never_calls_provider(client, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('A disabled app must not call a provider')
    monkeypatch.setattr(extraction.httpx, 'AsyncClient', forbidden)
    response = client.post('/api/extract', files={'file': ('bill.pdf', pdf(), 'application/pdf')})
    assert response.status_code == 503
    assert asyncio.run(_disabled_direct_call()).status == 503


async def _disabled_direct_call():
    try:
        await extraction.extract_live(Document(pdf(), 'bill.pdf', 'application/pdf', 1))
    except extraction.ExtractionError as exc:
        return exc
    pytest.fail('Expected disabled-live error')


@pytest.mark.parametrize('content,name', [(b'not pdf', 'bill.pdf'), (b'abc', 'bill.exe'), (b'', 'bill.png'), (pdf(11), 'bill.pdf'), (pdf(encrypted=True), 'bill.pdf')])
def test_bad_files(content, name):
    with pytest.raises(InvalidDocument):
        validate_document(content, name)


def test_image_validation_and_orientation():
    image = Image.new('RGB', (12, 24), 'white')
    exif = image.getexif()
    exif[274] = 6
    source = BytesIO()
    image.save(source, format='JPEG', exif=exif)
    result = validate_document(source.getvalue(), 'bill.jpg')
    with Image.open(BytesIO(result.data)) as normalized:
        assert normalized.size == (24, 12)
        assert 274 not in normalized.getexif()
    with pytest.raises(InvalidDocument):
        validate_document(source.getvalue(), 'bill.png')


def test_transparent_image_is_flattened_on_white():
    output = BytesIO()
    Image.new('RGBA', (10, 10), (0, 0, 0, 0)).save(output, format='PNG')
    document = validate_document(output.getvalue(), 'bill.png')
    with Image.open(BytesIO(document.data)) as image:
        assert image.getpixel((1, 1)) == (255, 255, 255)


@pytest.mark.parametrize('kind,multiple', [('other', False), ('uncertain', False), ('electricity_bill', True)])
def test_inappropriate_extractions_are_not_autofilled(kind, multiple):
    value = BillExtraction.model_validate(dict(sample(), document_type=kind, multiple_supplies=multiple))
    result = extraction.make_result(value, Document(pdf(), 'bill.pdf', 'application/pdf', 1), mode='live', metrics=None)
    assert all(result['extraction'][key]['value'] is None for key in ('full_name', 'address', 'city', 'postal_code', 'supply_number'))
    assert result['warnings']


def test_demo_corrections_idempotency(client):
    result = client.post('/api/demo/2').json()
    assert result['mode'] == 'demo' and result['metrics'] is None
    assert result['extraction']['address']['value'] == extraction.load_fixtures()[1]['expected_extraction']['address']['value']
    assert '14' in result['extraction']['mailing_address']
    assert result['warnings']
    body = submission(result['request_id'])
    body['address'] = 'ΔΙΟΡΘΩΜΕΝΗ ΟΔΟΣ 10'
    response = client.post('/api/submissions', json=body)
    assert response.status_code == 200
    repeat = client.post('/api/submissions', json=body)
    assert repeat.json()['submission_id'] == response.json()['submission_id']
    assert repeat.json()['duplicate'] is True
    body['address'] = 'ΑΛΛΗ ΟΔΟΣ 20'
    assert client.post('/api/submissions', json=body).status_code == 409
    with storage.database() as db:
        assert db.execute('SELECT count(*) FROM submissions').fetchone()[0] == 1
        stored = json.loads(db.execute('SELECT payload FROM submissions').fetchone()[0])
        assert stored['address'] == 'ΔΙΟΡΘΩΜΕΝΗ ΟΔΟΣ 10'


def test_all_sample_supply_numbers_fit():
    for fixture in extraction.load_fixtures():
        data = fixture['expected_extraction']
        model = BillExtraction.model_validate(data)
        values = {key: value['value'] for key, value in data.items() if isinstance(value, dict)}
        Submission(**values, request_id='a'*32, confirmed=True)
        assert extraction.review_warnings(model, 3) == model.warnings


def test_submission_requires_confirmation_and_known_request(client):
    body = submission('a'*32)
    body['confirmed'] = False
    assert client.post('/api/submissions', json=body).status_code == 422
    body['confirmed'] = True
    assert client.post('/api/submissions', json=body).status_code == 404
    body['postal_code'] = 'ABCDE'
    assert client.post('/api/submissions', json=body).status_code == 422


def test_concurrent_submission(client):
    result = client.post('/api/demo/1').json()
    value = Submission(**submission(result['request_id']))
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: storage.submit(value), range(4)))
    assert len({item['submission_id'] for item in results}) == 1


def test_expired_extraction(client):
    result = client.post('/api/demo/1').json()
    with storage.database() as db:
        db.execute("UPDATE extractions SET created_at='2000-01-01T00:00:00+00:00'")
    assert client.post('/api/submissions', json=submission(result['request_id'])).status_code == 404


def test_path_and_cross_origin_rejected(client):
    assert client.get('/api/samples/999/file').status_code == 404
    assert client.post('/api/demo/1', headers={'Origin': 'https://other.example'}).status_code == 403
    assert client.post('/api/demo/1', content=b'x'*(64*1024+1)).status_code == 413


def test_privacy_headers_and_no_cookies(client):
    response = client.get('/api/health')
    assert response.headers['cache-control'] == 'no-store'
    assert 'set-cookie' not in response.headers
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert response.headers['x-frame-options'] == 'DENY'
    assert "frame-ancestors 'none'" in response.headers['content-security-policy']
    assert 'microphone=()' in response.headers['permissions-policy']


def test_license_download_and_compression(client):
    (main.ROOT/'THIRD_PARTY_NOTICES.txt').write_text('License notice\n'*300, encoding='utf-8')
    response = client.get('/api/legal/third-party-notices', headers={'Accept-Encoding': 'gzip'})
    assert response.status_code == 200
    assert response.headers['content-encoding'] == 'gzip'
    assert 'THIRD_PARTY_NOTICES.txt' in response.headers['content-disposition']
    assert 'License notice' in response.text


def test_cost_calculation(monkeypatch):
    monkeypatch.setenv('USD_TO_EUR', '0.9')
    cost = extraction.calculate_cost('gpt-5.4-mini-2026-03-17', 2000, 1000, 400)
    assert cost['usd'] == pytest.approx(.002625)
    assert cost['eur'] == pytest.approx(.0023625)
    monkeypatch.setenv('USD_TO_EUR', 'NaN')
    assert extraction.calculate_cost('gpt-6.1-terra', 1000, 0, 100)['eur'] is None


def provider_mock(monkeypatch, *, status=200, payload=None, timeout=False):
    monkeypatch.setenv('ENABLE_LIVE_API', 'true')
    monkeypatch.setenv('OPENAI_API_KEY', 'unit-test-not-a-real-key')
    original = httpx.AsyncClient
    calls = []
    def handler(request):
        calls.append(json.loads(request.content))
        if timeout:
            raise httpx.ReadTimeout('test', request=request)
        return httpx.Response(status, json=payload or {})
    monkeypatch.setattr(extraction.httpx, 'AsyncClient', lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    return calls


def completed(text=None):
    return {'id': 'offline-test', 'model': 'gpt-5.4-mini-2026-03-17', 'status': 'completed',
            'output': [{'content': [{'type': 'output_text', 'text': text or json.dumps(sample())}]}],
            'usage': {'input_tokens': 2000, 'output_tokens': 400, 'input_tokens_details': {'cached_tokens': 1000}}}


def test_provider_contract_offline(monkeypatch):
    calls = provider_mock(monkeypatch, payload=completed())
    result = asyncio.run(extraction.extract_live(Document(pdf(), 'bill.pdf', 'application/pdf', 1)))
    assert result['metrics']['input_tokens'] == 2000
    assert len(calls) == 1
    assert calls[0]['store'] is False
    assert calls[0]['text']['format']['strict'] is True
    assert calls[0]['input'][1]['content'][0]['type'] == 'input_file'
    schema = calls[0]['text']['format']['schema']
    assert schema['additionalProperties'] is False
    for definition in schema['$defs'].values():
        if definition.get('type') == 'object':
            assert definition['additionalProperties'] is False


@pytest.mark.parametrize('status,payload,timeout,expected_status', [
    (429, {}, False, 429), (401, {}, False, 503), (500, {}, False, 502),
    (200, {'status': 'incomplete'}, False, 502),
    (200, {'status': 'completed', 'output': [{'content': [{'type': 'refusal'}]}]}, False, 502),
    (200, completed('{"unexpected":true}'), False, 502), (200, {}, True, 504),
])
def test_provider_failures_have_no_retry(monkeypatch, status, payload, timeout, expected_status):
    calls = provider_mock(monkeypatch, status=status, payload=payload, timeout=timeout)
    with pytest.raises(extraction.ExtractionError) as error:
        asyncio.run(extraction.extract_live(Document(pdf(), 'bill.pdf', 'application/pdf', 1)))
    assert error.value.status == expected_status
    assert len(calls) == 1
