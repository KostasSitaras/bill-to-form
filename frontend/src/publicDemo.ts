import fixtures from './portfolio-fixtures.json';

const requests = new Map<string, {receipt?: string; payload?: string}>();
export async function demoApi(path: string, init?: RequestInit): Promise<unknown> {
  if (path === '/api/health') return {status: 'ok', live_enabled: false, key_configured: false};
  if (path === '/api/samples') return fixtures.map(item => ({id:item.id, provider:item.provider,
    filename:`portfolio-example-${item.id}.svg`, available:true, preview_url:`${import.meta.env.BASE_URL}demo/sample-${item.id}.svg`}));
  if (path.startsWith('/api/demo/')) {
    const item = fixtures.find(value => value.id === path.split('/').pop());
    if (!item) throw new Error('Το δείγμα δεν βρέθηκε.');
    const request_id = crypto.randomUUID().replaceAll('-', '');
    requests.set(request_id, {});
    return {request_id, mode:'demo', storage:'browser_memory', created_at:new Date().toISOString(),
      pages:1, extraction:item.expected_extraction, warnings:item.expected_extraction.warnings,
      review_required:true, metrics:null};
  }
  if (path === '/api/submissions') {
    const payload = JSON.parse(String(init?.body || '{}'));
    const request = requests.get(payload.request_id);
    if (!request || payload.confirmed !== true) throw new Error('Φορτώστε δείγμα και επιβεβαιώστε τη φόρμα.');
    if (!/^[0-9]{5}$/.test(payload.postal_code) || !/^[0-9 -]+$/.test(payload.supply_number) || !/^[0-9]{8,12}$/.test(payload.supply_number.replace(/[ -]/g,''))) throw new Error('Ελέγξτε τον ΤΚ και τον αριθμό παροχής.');
    if (request.payload && request.payload !== init?.body) throw new Error('Η φόρμα έχει ήδη υποβληθεί με άλλα στοιχεία.');
    request.payload = String(init?.body);
    request.receipt ||= `demo-${crypto.randomUUID()}`;
    return {submission_id:request.receipt};
  }
  throw new Error('Αυτή η λειτουργία δεν διατίθεται στο στατικό portfolio demo.');
}
