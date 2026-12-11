import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from 'react';

const PdfPreview = lazy(() => import('./PdfPreview'));
const publicDemo = import.meta.env.VITE_PUBLIC_DEMO === 'true';
const LegalDialog = lazy(() => import('./LegalDialog'));
const legalTitles = {privacy: 'Απόρρητο', cookies: 'Cookies', terms: 'Χρήση επίδειξης', licenses: 'Άδειες & δημιουργός'};
function legalHash() { const key = window.location.hash.slice(1); return Object.hasOwn(legalTitles, key) ? key : ''; }

const labels = {
  full_name: 'Ονοματεπώνυμο δικαιούχου', address: 'Διεύθυνση παροχής', postal_code: 'Ταχυδρομικός κώδικας',
  city: 'Πόλη / Περιοχή παροχής', supply_number: 'Αριθμός παροχής',
};
type FieldName = keyof typeof labels;
type FormValues = Record<FieldName, string>;
type Evidence = { value: string | null; page: number | null; evidence: string | null };
type Result = {
  request_id: string; mode: 'demo' | 'live'; warnings: string[];
  extraction: Record<FieldName, Evidence> & { mailing_address: string | null; document_type: string };
  metrics: null | { latency_seconds: number; input_tokens: number; output_tokens: number; model: string; cost: { eur: number | null; usd: number | null } };
};
type Sample = { id: string; provider: string; filename: string; available: boolean; preview_url?: string };
const empty: FormValues = { full_name: '', address: '', postal_code: '', city: '', supply_number: '' };

async function api<T>(url: string, init?: RequestInit): Promise<T> {
  if (publicDemo) { const adapter = await import('./publicDemo'); return adapter.demoApi(url, init) as Promise<T>; }
  const response = await fetch(url, init);
  const body = await response.json();
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === 'string' ? detail : 'Ελέγξτε τα πεδία και προσπαθήστε ξανά.');
  }
  return body as T;
}

export default function App() {
  const [legal, setLegal] = useState(legalHash);
  const [samples, setSamples] = useState<Sample[]>([]);
  const [live, setLive] = useState(false);
  const [ready, setReady] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState('');
  const [image, setImage] = useState(false);
  const [filename, setFilename] = useState('');
  const [result, setResult] = useState<Result | null>(null);
  const [values, setValues] = useState<FormValues>(empty);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [receipt, setReceipt] = useState('');
  const [exportUrl, setExportUrl] = useState('');
  const receiptRef = useRef<HTMLDivElement>(null);

  useEffect(() => {const changed = () => setLegal(legalHash()); window.addEventListener('hashchange', changed); return () => window.removeEventListener('hashchange', changed);}, []);

  useEffect(() => {
    let active = true;
    Promise.all([api<Sample[]>('/api/samples'), api<{live_enabled: boolean; key_configured: boolean}>('/api/health')])
      .then(([items, health]) => { if (active) { setSamples(items); setLive(health.live_enabled && health.key_configured); setReady(true); } })
      .catch(() => { if (active) setError('Δεν υπάρχει σύνδεση με τον server. Ελέγξτε ότι το backend τρέχει.'); });
    return () => { active = false; };
  }, []);
  useEffect(() => () => { if (preview.startsWith('blob:')) URL.revokeObjectURL(preview); }, [preview]);
  useEffect(() => {
    if (!result) { setExportUrl(''); return; }
    const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' }));
    setExportUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [result]);
  useEffect(() => { if (receipt) receiptRef.current?.focus(); }, [receipt]);

  function resetResult() {
    setResult(null); setValues(empty); setConfirmed(false); setReceipt(''); setError('');
  }
  function fill(data: Result) {
    setResult(data);
    const next = { ...empty };
    for (const key of Object.keys(labels) as FieldName[]) next[key] = data.extraction[key].value ?? '';
    next.postal_code = next.postal_code.replace(/\s/g, '');
    setValues(next); setConfirmed(false);
  }
  function chooseFile(next?: File) {
    resetResult(); setFile(null); setPreview(''); setFilename('');
    if (!next) return;
    if (!/\.(pdf|jpe?g|png)$/i.test(next.name) || next.size > 15*1024*1024 || !next.size) {
      setError('Επιλέξτε PDF, JPG ή PNG έως 15 MB.'); return;
    }
    setFile(next); setFilename(next.name); setImage(!/\.pdf$/i.test(next.name));
    setPreview(URL.createObjectURL(next));
  }
  async function demo(sample: Sample) {
    resetResult(); setFile(null); setImage(!!sample.preview_url); setFilename(sample.filename);
    setPreview(sample.preview_url || `/api/samples/${sample.id}/file`); setBusy('Φόρτωση δοκιμαστικού δείγματος…');
    try { fill(await api<Result>(`/api/demo/${sample.id}`, {method: 'POST'})); }
    catch (err) { setError((err as Error).message); }
    finally { setBusy(''); }
  }
  async function extract() {
    if (!file || !live) return;
    resetResult(); setBusy('Ανάγνωση λογαριασμού από το μοντέλο…');
    const body = new FormData(); body.append('file', file);
    try { fill(await api<Result>('/api/extract', {method: 'POST', body})); }
    catch (err) { setError((err as Error).message); }
    finally { setBusy(''); }
  }
  async function submit(event: FormEvent) {
    event.preventDefault(); if (!result || !confirmed || receipt) return;
    setBusy('Αποθήκευση επιβεβαιωμένων στοιχείων…'); setError('');
    try {
      const body = {...values, postal_code: values.postal_code.replace(/\s/g, ''), request_id: result.request_id, confirmed};
      const data = await api<{submission_id: string}>('/api/submissions', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
      setReceipt(data.submission_id);
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(''); }
  }

  return <>
    <header className="topbar"><a className="brand" href={import.meta.env.BASE_URL} aria-label="Bill to Form αρχική"><span className="brand-icon">B<span>↗</span></span> bill<span className="brand-arrow">→</span>form</a><span className="topbar-note">ΕΛΕΓΧΟΣ ΣΤΟΙΧΕΙΩΝ ΠΑΡΟΧΗΣ</span><span className={`mode ${live ? 'live' : ''}`}><i />{live ? 'API ενεργό' : publicDemo ? 'Portfolio demo' : 'Τοπική επίδειξη'}</span></header>
    <main>
      <section className="intro"><div><p className="eyebrow">ΑΠΟ ΤΟ ΕΓΓΡΑΦΟ ΣΤΗ ΦΟΡΜΑ</p><h1>Λιγότερη πληκτρολόγηση.<br/><span>Περισσότερος έλεγχος.</span></h1><p className="intro-copy">Ανεβάστε τον λογαριασμό, ελέγξτε τα στοιχεία της παροχής<br className="desktop-break"/> και επιβεβαιώστε πριν από την καταχώριση.</p></div><ol className="steps" aria-label="Βήματα"><li className="active"><b>01</b> Ανέβασμα</li><li className={result ? 'active' : ''}><b>02</b> Έλεγχος</li><li className={receipt ? 'active' : ''}><b>03</b> Καταχώριση</li></ol></section>
      {!live && <div className="demo-notice"><span className="notice-icon">i</span><div><strong>Δοκιμάστε τη ροή χωρίς κλήση API.</strong><p>Τα τρία δείγματα χρησιμοποιούν χειροκίνητα καταγεγραμμένες τιμές. Δεν αποτελούν αποτελέσματα μοντέλου και δεν έχουν χρέωση API.</p></div></div>}
      {publicDemo && <div className="demo-notice"><div><strong>Δημόσια επίδειξη portfolio · μόνο πλασματικά δείγματα.</strong><p>Η φόρμα λειτουργεί στη μνήμη του browser, χωρίς backend ή μόνιμη αποθήκευση. Δεν αποστέλλονται έγγραφα σε μοντέλο. <a href="https://github.com/KostasSitaras/bill-to-form" target="_blank" rel="noreferrer">Δείτε τον κώδικα ↗</a></p></div></div>}
      <section className="upload-panel" aria-labelledby="upload-title"><div className="panel-heading"><div><p className="eyebrow">01 / ΕΓΓΡΑΦΟ</p><h2 id="upload-title">Ο λογαριασμός σας</h2></div><span className="subtle">PDF · JPG · PNG / έως 15 MB</span></div>
        <p className="upload-privacy">Για την επίδειξη χρησιμοποιήστε μόνο πλασματικά ή ανωνυμοποιημένα στοιχεία. <a href="#privacy">Πώς διαχειριζόμαστε τα δεδομένα</a>.</p>
        <div className="upload-options"><label className={`upload-zone ${busy ? 'disabled' : ''}`}><span className="upload-symbol">↥</span><span><strong>{file ? file.name : 'Επιλέξτε αρχείο από τον υπολογιστή'}</strong><small>PDF έως 10 σελίδες · εικόνα έως 25 megapixels</small></span><input aria-label="Ανέβασμα λογαριασμού" type="file" accept=".pdf,.jpg,.jpeg,.png" disabled={!!busy} onChange={e => chooseFile(e.target.files?.[0])}/></label><div className="sample-options"><span className="eyebrow">Ή ΑΝΟΙΞΤΕ ΕΝΑ ΔΕΙΓΜΑ</span><div className="sample-buttons">{samples.map(sample => <button key={sample.id} disabled={!!busy || !sample.available} onClick={() => demo(sample)}>{sample.provider}<span>↗</span></button>)}</div></div></div>
        {file && <div className="extract-action"><p>{live ? 'Το αρχείο θα σταλεί στο API που έχει ρυθμιστεί στον server.' : 'Η προεπισκόπηση είναι διαθέσιμη. Για εξαγωγή νέου αρχείου απαιτείται ενεργοποίηση API στον server.'}</p><button className="primary" disabled={!live || !!busy || !ready} onClick={extract}>Εξαγωγή στοιχείων <span>→</span></button></div>}
      </section>
      {busy && <div className="status" role="status"><span className="spinner"/>{busy}</div>}
      {error && <div className="error" role="alert">{error}</div>}
      <div className="workspace">
        <section className="document-panel" aria-label="Προεπισκόπηση εγγράφου"><div className="document-heading"><span>ΠΡΟΕΠΙΣΚΟΠΗΣΗ</span><span className="filename">{filename || 'Χωρίς αρχείο'}</span></div>{preview ? <div className="document-view">{image ? <img src={preview} alt="Ο ανεβασμένος λογαριασμός"/> : <Suspense fallback={<p className="pdf-message">Φόρτωση προβολής PDF…</p>}><PdfPreview key={preview} src={preview}/></Suspense>}<a className="document-link" href={preview} target="_blank" rel="noreferrer">Άνοιγμα σε ξεχωριστή καρτέλα ↗</a></div> : <div className="empty-document"><span>▤</span><h3>Το έγγραφο, δίπλα στα στοιχεία.</h3><p>Επιλέξτε αρχείο ή δοκιμαστικό δείγμα<br/>για να ξεκινήσετε τον έλεγχο.</p></div>}</section>
        <section className="form-panel" aria-labelledby="form-title"><div className="panel-heading"><div><p className="eyebrow">02 / ΕΠΙΒΕΒΑΙΩΣΗ</p><h2 id="form-title">Στοιχεία παροχής</h2></div><span className="field-count">5 πεδία</span></div><p className="form-description">Ελέγξτε τα στοιχεία με βάση το έγγραφο. Μπορείτε να διορθώσετε κάθε πεδίο.</p>
          {result?.mode === 'demo' && <p className="fixture-label">ΔΕΙΓΜΑ ΕΠΙΔΕΙΞΗΣ · ΧΕΙΡΟΚΙΝΗΤΕΣ ΤΙΜΕΣ</p>}
          {!!result?.warnings.length && <div className="warnings"><strong>Χρειάζεται προσοχή</strong><ul>{result.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul></div>}
          <form onSubmit={submit}><fieldset disabled={!result || !!busy || !!receipt}><div className="fields">{(Object.keys(labels) as FieldName[]).map(key => <div className={`field ${key === 'postal_code' || key === 'city' ? 'half' : ''}`} key={key}><label htmlFor={key}>{labels[key]}</label><input id={key} name={key} required minLength={key === 'supply_number' ? 8 : 2} maxLength={key === 'supply_number' ? 30 : key === 'postal_code' ? 5 : 200} pattern={key === 'postal_code' ? '[0-9]{5}' : key === 'supply_number' ? '[0-9 -]+' : undefined} inputMode={key === 'postal_code' || key === 'supply_number' ? 'numeric' : 'text'} autoComplete="off" placeholder={result ? 'Συμπληρώστε το στοιχείο' : 'Αναμονή εγγράφου…'} value={values[key]} onChange={e => {setValues({...values, [key]: e.target.value}); setConfirmed(false);}}/>{result && <details className="evidence"><summary>{result.extraction[key].page ? `Πηγή: σελίδα ${result.extraction[key].page}` : 'Δεν υπάρχει τεκμήριο'}{values[key] !== (result.extraction[key].value ?? '').replace(key === 'postal_code' ? /\s/g : /$^/, '') && <span> · Διορθώθηκε</span>}</summary><p>{result.extraction[key].evidence || 'Το πεδίο χρειάζεται χειροκίνητη συμπλήρωση.'}</p></details>}</div>)}</div>
          <label className="confirmation"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)}/><span>Έλεγξα τον δικαιούχο, τη διεύθυνση και τον αριθμό παροχής στο έγγραφο και επιβεβαιώνω τα στοιχεία.</span></label><button className="primary submit" type="submit" disabled={!confirmed}>Επιβεβαίωση & καταχώριση <span>→</span></button></fieldset></form>
          {receipt && <div ref={receiptRef} tabIndex={-1} className="receipt" role="status"><strong>{publicDemo ? 'Η προσομοίωση υποβολής ολοκληρώθηκε.' : 'Η φόρμα καταχωρίστηκε.'}</strong><p>Κωδικός: <code>{receipt}</code></p><p>{publicDemo ? 'Η φόρμα παραμένει μόνο στη μνήμη αυτής της σελίδας. Δεν έγινε αποστολή ή μόνιμη αποθήκευση.' : 'Αποθηκεύτηκαν τα επιβεβαιωμένα στοιχεία. Δεν δημιουργήθηκε σύμβαση ρεύματος.'}</p></div>}
          {result && <div className="result-footer"><a href={exportUrl} download={`extraction-${result.mode}.json`}>Λήψη αρχικής εξαγωγής JSON ↓</a>{result.metrics ? <span>{result.metrics.latency_seconds}s · {result.metrics.input_tokens.toLocaleString('el-GR')} tokens εισόδου · {result.metrics.output_tokens.toLocaleString('el-GR')} εξόδου{result.metrics.cost.eur !== null ? ` · €${result.metrics.cost.eur.toFixed(5)}` : ''}</span> : <span>Χρόνος μοντέλου, tokens και κόστος: δεν μετρήθηκαν.</span>}</div>}
        </section>
      </div>
      <footer><div><p>© 2026 · Κωνσταντίνος Σιταράς · Bill to Form</p><p>{publicDemo ? 'Portfolio demo' : 'Τοπική επίδειξη'} · Χωρίς cookies παρακολούθησης</p></div><nav className="footer-links" aria-label="Πολιτικές και ενημερώσεις">{Object.entries(legalTitles).map(([key, title]) => <a key={key} href={`#${key}`}>{title}</a>)}</nav></footer>
    </main>
    {legal && <Suspense fallback={<div className="status" role="status">Φόρτωση ενημέρωσης…</div>}><LegalDialog page={legal} onDismiss={() => {history.replaceState(null, '', location.pathname + location.search); setLegal('');}}/></Suspense>}
  </>;
}
