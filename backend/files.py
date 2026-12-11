from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader

MAX_BYTES = 15 * 1024 * 1024
MAX_PAGES = 10
MAX_PIXELS = 25_000_000


class InvalidDocument(ValueError):
    pass


@dataclass
class Document:
    data: bytes
    filename: str
    mime: str
    pages: int


def validate_document(data: bytes, filename: str) -> Document:
    if not data or len(data) > MAX_BYTES:
        raise InvalidDocument('Το αρχείο πρέπει να έχει μέγεθος από 1 byte έως 15 MB.')
    extension = Path(filename).suffix.lower()
    if extension == '.pdf':
        if not data.startswith(b'%PDF-'):
            raise InvalidDocument('Το περιεχόμενο δεν είναι έγκυρο PDF.')
        try:
            reader = PdfReader(BytesIO(data), strict=True)
            if reader.is_encrypted:
                raise InvalidDocument('Ανεβάστε PDF χωρίς κωδικό πρόσβασης.')
            pages = len(reader.pages)
            if not 1 <= pages <= MAX_PAGES:
                raise InvalidDocument('Το PDF πρέπει να περιέχει 1–10 σελίδες.')
            # Force page dictionaries to be parsed before a provider call.
            for page in reader.pages:
                _ = page.mediabox
        except InvalidDocument:
            raise
        except Exception as exc:
            raise InvalidDocument('Το PDF είναι κατεστραμμένο ή δεν μπορεί να διαβαστεί.') from exc
        return Document(data, 'bill.pdf', 'application/pdf', pages)
    if extension not in {'.jpg', '.jpeg', '.png'}:
        raise InvalidDocument('Επιτρέπονται μόνο PDF, JPG και PNG.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as original:
                expected = 'PNG' if extension == '.png' else 'JPEG'
                if original.format != expected:
                    raise InvalidDocument('Η κατάληξη δεν συμφωνεί με τον τύπο της εικόνας.')
                if original.width * original.height > MAX_PIXELS:
                    raise InvalidDocument('Η εικόνα υπερβαίνει τα 25 megapixels.')
                if getattr(original, 'n_frames', 1) != 1:
                    raise InvalidDocument('Ανεβάστε στατική εικόνα, χωρίς πολλαπλά καρέ.')
                original.load()
                oriented = ImageOps.exif_transpose(original).convert('RGBA')
                background = Image.new('RGBA', oriented.size, 'white')
                image = Image.alpha_composite(background, oriented).convert('RGB')
                image.thumbnail((3000, 3000))
                output = BytesIO()
                image.save(output, format='JPEG', quality=95)
    except InvalidDocument:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise InvalidDocument('Η εικόνα είναι κατεστραμμένη ή μη υποστηριζόμενη.') from exc
    return Document(output.getvalue(), 'bill.jpg', 'image/jpeg', 1)
