import { useEffect, useRef, useState } from 'react';
import type { PDFDocumentProxy, RenderTask } from 'pdfjs-dist';
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';

export default function PdfPreview({ src }: { src: string }) {
  const [document, setDocument] = useState<PDFDocumentProxy | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    let active = true;
    let destroy: (() => void) | undefined;
    import('pdfjs-dist').then(pdf => {
      if (!active) return;
      pdf.GlobalWorkerOptions.workerSrc = workerUrl;
      const task = pdf.getDocument({ url: src });
      destroy = () => { void task.destroy(); };
      return task.promise.then(value => {
        if (!active) return;
        if (value.numPages > 10) { setError('Η προεπισκόπηση υποστηρίζει έως 10 σελίδες.'); setLoading(false); return; }
        setDocument(value);
      });
    }).catch(() => { if (active) { setError('Το PDF δεν μπορεί να προβληθεί. Δοκιμάστε το άνοιγμα σε ξεχωριστή καρτέλα.'); setLoading(false); } });
    return () => { active = false; destroy?.(); };
  }, [src]);

  useEffect(() => {
    if (!document) return;
    let active = true;
    let render: RenderTask | undefined;
    setLoading(true);
    document.getPage(page).then(value => {
      if (!active || !canvas.current) return;
      const natural = value.getViewport({ scale: 1 });
      const targetWidth = Math.min(1500, Math.max(750, (canvas.current.parentElement?.clientWidth || 600) * Math.min(devicePixelRatio || 1, 2)));
      const viewport = value.getViewport({ scale: Math.min(targetWidth/natural.width, 2000/natural.height) });
      canvas.current.width = viewport.width;
      canvas.current.height = viewport.height;
      render = value.render({ canvas: canvas.current, viewport });
      return render.promise;
    }).then(() => { if (active) setLoading(false); })
      .catch(() => { if (active) { setError('Η σελίδα δεν μπορεί να προβληθεί.'); setLoading(false); } });
    return () => { active = false; render?.cancel(); };
  }, [document, page]);

  return <div className="pdf-preview">
    <div className="pdf-controls"><button disabled={!document || page === 1 || loading} onClick={() => setPage(current => current-1)} aria-label="Προηγούμενη σελίδα">←</button><span>Σελίδα {page} / {document?.numPages ?? '…'}</span><button disabled={!document || page === document.numPages || loading} onClick={() => setPage(current => current+1)} aria-label="Επόμενη σελίδα">→</button></div>
    {loading && !error && <p className="pdf-message" role="status">Φόρτωση σελίδας…</p>}
    {error ? <p className="pdf-message" role="alert">{error}</p> : <canvas ref={canvas} aria-label={`Σελίδα ${page} του λογαριασμού`} role="img" style={{visibility: loading ? 'hidden' : 'visible'}}/>}
  </div>;
}
