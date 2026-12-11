"""Explicitly paid live evaluation; never invoked by tests or normal startup."""
import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
from backend.extraction import ROOT, ExtractionError, extract_live, load_fixtures
from backend.files import validate_document
from backend.models import FORM_FIELDS, normalized_supply


def normalize(key, value):
    value = unicodedata.normalize('NFD', value or '').upper()
    value = ''.join(char for char in value if not unicodedata.combining(char))
    if key == 'supply_number':
        return normalized_supply(value)
    if key == 'postal_code':
        return value.replace(' ', '')
    return re.sub(r'\s+', ' ', value).strip()


async def run(args):
    load_dotenv(ROOT/'.env', override=False)
    if not args.allow_paid_calls:
        raise SystemExit('Δεν έγιναν κλήσεις. Απαιτείται ρητά --allow-paid-calls και ENABLE_LIVE_API=true.')
    if os.getenv('ENABLE_LIVE_API', '').lower() != 'true' or not os.getenv('OPENAI_API_KEY'):
        raise SystemExit('Απαιτείται εξουσιοδοτημένο API account και ενεργοποίηση στο .env.')
    if not os.getenv('USD_TO_EUR') or not os.getenv('FX_SOURCE'):
        raise SystemExit('Ορίστε τεκμηριωμένα USD_TO_EUR και FX_SOURCE για τα παραδοτέα σε ευρώ.')
    fixtures = load_fixtures()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    summary = []
    # Preflight all files before any paid call.
    documents = [(fixture, validate_document((ROOT/fixture['filename']).read_bytes(), fixture['filename'])) for fixture in fixtures]
    for repetition in range(args.repeats):
        # Alternate order to reduce model-order bias without changing inputs.
        models = args.models if repetition % 2 == 0 else list(reversed(args.models))
        for fixture, document in documents:
            for model in models:
                started = perf_counter()
                record = {'sample_id': fixture['id'], 'filename': fixture['filename'], 'requested_model': model,
                          'repetition': repetition+1, 'source_sha256': hashlib.sha256((ROOT/fixture['filename']).read_bytes()).hexdigest()}
                try:
                    result = await extract_live(document, model=model)
                    record.update(result)
                    record['field_correct'] = {
                        key: normalize(key, result['extraction'][key]['value']) == normalize(key, fixture['expected_extraction'][key]['value'])
                        for key in FORM_FIELDS
                    }
                    record['all_fields_correct'] = all(record['field_correct'].values())
                    record['status'] = 'success'
                except ExtractionError as exc:
                    record.update(status='failed', error=exc.message, elapsed_seconds=round(perf_counter()-started, 3),
                                  metrics=None, billing_note='Η αποτυχημένη κλήση μπορεί να χρεώθηκε. Ελέγξτε το provider billing.')
                destination = output/f"sample-{fixture['id']}-{model}-run-{repetition+1}.json"
                if destination.exists():
                    # Preserve previous measurements; do not overwrite evidence.
                    destination = output/f"{destination.stem}-{__import__('uuid').uuid4().hex[:8]}.json"
                destination.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
                summary.append(record)
                print(f"{fixture['filename']} / {model}: {record['status']}")
                if record['status'] == 'failed':
                    raise SystemExit('Σταμάτησε στο πρώτο σφάλμα για να περιοριστούν οι χρεώσεις. Οι προηγούμενες μετρήσεις διατηρήθηκαν.')
    # Summary is derived from saved evidence. Never combine it with mock tests.
    (output/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-paid-calls', action='store_true')
    parser.add_argument('--models', nargs='+', default=['gpt-5.4-mini-2026-03-17', 'gpt-6.1-terra'])
    parser.add_argument('--repeats', type=int, choices=range(1, 6), default=1)
    parser.add_argument('--output', default='results/live')
    asyncio.run(run(parser.parse_args()))
