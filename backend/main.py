import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from . import storage
from .extraction import ROOT, ExtractionError, extract_demo, extract_live, load_fixtures
from .files import MAX_BYTES, Document, InvalidDocument, validate_document
from .models import Submission

load_dotenv(ROOT / '.env', override=False)
SAMPLES = {item['id']: item for item in load_fixtures()}


@asynccontextmanager
async def lifespan(app):
    storage.cleanup()
    yield


app = FastAPI(title='Bill → Form', version='0.1.0', lifespan=lifespan)
live_slots = asyncio.Semaphore(2)


class RequestLimits:
    """Bound the multipart body before Starlette spools any file to disk."""
    def __init__(self, application):
        self.app = application

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] not in {'POST', 'PUT', 'PATCH'}:
            return await self.app(scope, receive, send)
        headers = dict(scope['headers'])
        # No cross-origin browser writes to this local, unauthenticated demo.
        origin = headers.get(b'origin', b'').decode()
        if origin and origin not in {'http://localhost:5173', 'http://127.0.0.1:5173', 'http://localhost:8000', 'http://127.0.0.1:8000'}:
            return await JSONResponse({'detail': 'Μη επιτρεπόμενη προέλευση αιτήματος.'}, status_code=403)(scope, receive, send)
        limit = MAX_BYTES + 1024*1024 if scope['path'] == '/api/extract' else 64*1024
        chunks, total = [], 0
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            chunk = message.get('body', b'')
            total += len(chunk)
            if total > limit:
                return await JSONResponse({'detail': 'Το αίτημα υπερβαίνει το επιτρεπόμενο μέγεθος.'}, status_code=413)(scope, receive, send)
            chunks.append(chunk)
            if not message.get('more_body', False):
                break
        body = b''.join(chunks)
        delivered = False

        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {'type': 'http.request', 'body': body, 'more_body': False}
            return await receive()

        await self.app(scope, replay, send)


app.add_middleware(RequestLimits)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware('http')
async def no_cache_personal_data(request, call_next):
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    elif request.url.path.startswith('/assets/') and response.status_code == 200:
        response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
    else:
        response.headers['Cache-Control'] = 'no-cache'
    return response


@app.exception_handler(ExtractionError)
async def extraction_error(request, exc):
    return JSONResponse({'detail': exc.message}, status_code=exc.status)


@app.exception_handler(InvalidDocument)
async def document_error(request, exc):
    return JSONResponse({'detail': str(exc)}, status_code=422)


@app.exception_handler(storage.StorageError)
async def storage_error(request, exc):
    return JSONResponse({'detail': exc.message}, status_code=exc.status)


@app.get('/api/health')
def health():
    return {'status': 'ok', 'live_enabled': os.getenv('ENABLE_LIVE_API', 'false').lower() == 'true',
            'key_configured': bool(os.getenv('OPENAI_API_KEY', '').strip())}


@app.get('/api/samples')
def samples():
    return [{'id': key, 'provider': value['provider'], 'filename': value['filename'],
             'available': (ROOT/value['filename']).is_file() or (ROOT/f'frontend/public/demo/sample-{key}.svg').is_file(),
             **({'preview_url': f'/api/samples/{key}/file'} if not (ROOT/value['filename']).is_file() else {})} for key, value in SAMPLES.items()]


@app.get('/api/legal/third-party-notices')
def legal_notices():
    path = ROOT/'THIRD_PARTY_NOTICES.txt'
    if not path.is_file():
        raise HTTPException(404, 'Το αρχείο αδειών δεν είναι διαθέσιμο.')
    return FileResponse(path, media_type='text/plain; charset=utf-8', filename=path.name)


def sample_path(sample_id: str) -> Path:
    sample = SAMPLES.get(sample_id)
    if not sample:
        raise HTTPException(404, 'Το δείγμα δεν υπάρχει στον φάκελο εργασίας.')
    pdf = ROOT/sample['filename']
    image = ROOT/f'frontend/public/demo/sample-{sample_id}.svg'
    if pdf.is_file():
        return pdf
    if image.is_file():
        return image
    raise HTTPException(404, 'Το δείγμα δεν υπάρχει στον φάκελο εργασίας.')


@app.get('/api/samples/{sample_id}/file')
def sample_file(sample_id: str):
    path = sample_path(sample_id)
    return FileResponse(path, media_type='image/svg+xml' if path.suffix == '.svg' else 'application/pdf', headers={'Content-Disposition': 'inline', 'Cache-Control': 'no-store'})


@app.post('/api/demo/{sample_id}')
def demo(sample_id: str):
    path = sample_path(sample_id)
    document = Document(path.read_bytes(), path.name, 'image/svg+xml', 1) if path.suffix == '.svg' else validate_document(path.read_bytes(), path.name)
    result = extract_demo(sample_id, document)
    storage.save_extraction(result)
    return result


@app.post('/api/extract')
async def extract(file: UploadFile = File(...)):
    if os.getenv('ENABLE_LIVE_API', 'false').lower() != 'true':
        raise ExtractionError('Οι πραγματικές κλήσεις API είναι απενεργοποιημένες. Επιλέξτε δοκιμαστικό δείγμα.', 503)
    try:
        data = await file.read(MAX_BYTES+1)
        document = await asyncio.to_thread(validate_document, data, file.filename or '')
    finally:
        await file.close()
    # Fail fast under local demo overload, instead of accumulating paid calls.
    if live_slots.locked():
        raise ExtractionError('Γίνονται ήδη δύο εξαγωγές. Δοκιμάστε σε λίγο.', 429)
    async with live_slots:
        result = await extract_live(document)
    await asyncio.to_thread(storage.save_extraction, result)
    return result


@app.post('/api/submissions')
def submit(value: Submission):
    return storage.submit(value)


if (ROOT/'frontend/dist').is_dir():
    app.mount('/', StaticFiles(directory=ROOT/'frontend/dist', html=True), name='frontend')
