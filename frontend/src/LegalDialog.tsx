import { useEffect, useRef } from 'react';
import { legalPages } from './legalContent';

export default function LegalDialog({page, onDismiss}: {page: string; onDismiss: () => void}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const value = legalPages[page];
  useEffect(() => {
    const element = dialog.current;
    const priorOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    element?.showModal();
    return () => { element?.close(); document.body.style.overflow = priorOverflow; };
  }, []);
  useEffect(() => { content.current?.scrollTo(0, 0); }, [page]);
  return <dialog ref={dialog} className="legal-dialog" aria-labelledby="legal-title" onCancel={event => {event.preventDefault(); onDismiss();}}>
    <header className="legal-header"><div><p className="eyebrow">BILL TO FORM · ΕΠΙΔΕΙΞΗ</p><h2 id="legal-title">{value.title}</h2></div><button autoFocus onClick={onDismiss} aria-label="Κλείσιμο ενημέρωσης">✕</button></header>
    <nav className="legal-nav" aria-label="Ενημερώσεις εφαρμογής">{Object.entries(legalPages).map(([key, item]) => <a key={key} href={`#${key}`} aria-current={key === page ? 'page' : undefined}>{item.title}</a>)}</nav>
    <div className="legal-body" ref={content}>{value.sections.map(section => <section key={section.heading}><h3>{section.heading}</h3>{section.paragraphs.map(paragraph => <p key={paragraph}>{paragraph}</p>)}</section>)}
    {page === 'privacy' && <p><a href="https://developers.openai.com/api/docs/guides/your-data" target="_blank" rel="noreferrer">Πολιτική δεδομένων OpenAI ↗</a> · <a href="https://www.dpa.gr/" target="_blank" rel="noreferrer">Αρχή Προστασίας Δεδομένων ↗</a></p>}
    {page === 'licenses' && <p><a href={import.meta.env.VITE_PUBLIC_DEMO === 'true' ? `${import.meta.env.BASE_URL}THIRD_PARTY_NOTICES.txt` : '/api/legal/third-party-notices'} download="THIRD_PARTY_NOTICES.txt">Λήψη πλήρων αδειών βιβλιοθηκών ↓</a></p>}
    <p className="legal-scope">Πριν από χρήση πραγματικών δεδομένων απαιτείται ορισμός φορέα λειτουργίας, στοιχείων επικοινωνίας και έλεγχος της τελικής εγκατάστασης.</p></div>
  </dialog>;
}
