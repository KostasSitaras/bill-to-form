"""Create original synthetic public fixtures; preserve email evaluation labels privately."""
import copy
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = ROOT/'evaluation/ground_truth.json'
private = ROOT/'evaluation/private_ground_truth.json'
if not private.exists():
    private.write_bytes(source.read_bytes())
fixtures = []
for index, letter in enumerate('ΑΒΓ', 1):
    address = f'ΟΔΟΣ ΔΟΚΙΜΗΣ {22 if index == 2 else index*10}'
    city = 'ΠΟΛΗ ΔΟΚΙΜΗΣ'
    values = {'full_name':f'ΔΟΚΙΜΑΣΤΙΚΟΣ ΧΡΗΣΤΗΣ {letter}', 'address':address,
              'postal_code':'00000', 'city':city, 'supply_number':f'0 0000000{index}-00 0'}
    fields = {key:{'value':value,'page':1,'evidence':value} for key,value in values.items()}
    warnings = ['Η διεύθυνση αποστολής είναι ΟΔΟΣ ΔΟΚΙΜΗΣ 14, ενώ η παροχή βρίσκεται στην ΟΔΟ ΔΟΚΙΜΗΣ 22.'] if index == 2 else []
    extraction = dict(document_type='electricity_bill',multiple_supplies=False,**fields,
                      mailing_address='ΟΔΟΣ ΔΟΚΙΜΗΣ 14, 00000 ΠΟΛΗ ΔΟΚΙΜΗΣ' if index == 2 else f'{address}, 00000 {city}', warnings=warnings)
    fixtures.append({'id':str(index),'filename':f'portfolio-example-{index}.pdf','provider':f'Δείγμα {letter}',
                     'label_source':'original_synthetic_portfolio_fixture','expected_extraction':extraction})
    rows=''.join(f'<text x="45" y="{250+n*64}" font-size="13" fill="#687565">{html.escape(key)}</text><text x="45" y="{274+n*64}" font-size="18" fill="#234332">{html.escape(value)}</text>' for n,(key,value) in enumerate(zip(['Δικαιούχος','Διεύθυνση παροχής','ΤΚ / Περιοχή','Αριθμός παροχής'],[values['full_name'],address,'00000 / '+city,values['supply_number']])))
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="780" viewBox="0 0 640 780"><rect width="640" height="780" fill="#fff"/><rect width="640" height="100" fill="#193f33"/><text x="40" y="47" fill="#fff" font-size="25" font-family="Arial">Bill to Form / Δείγμα {letter}</text><text x="40" y="75" fill="#d5e0c7" font-size="12" font-family="Arial">ΠΛΑΣΜΑΤΙΚΟ ΕΓΓΡΑΦΟ — ΔΕΝ ΕΙΝΑΙ ΛΟΓΑΡΙΑΣΜΟΣ</text><g font-family="Arial"><text x="45" y="150" font-size="16" fill="#234332">Διεύθυνση αποστολής</text><text x="45" y="179" font-size="16" fill="#687565">{html.escape(extraction["mailing_address"])}</text>{rows}<rect x="40" y="560" width="560" height="110" rx="8" fill="#eff3e8"/><text x="60" y="596" font-size="14" fill="#56704b">Όλα τα στοιχεία δημιουργήθηκαν για το portfolio.</text><text x="60" y="625" font-size="14" fill="#56704b">Δεν χρησιμοποιείται πάροχος ενέργειας ή πραγματικός πελάτης.</text><text x="45" y="730" font-size="12" fill="#88947d">Επίδειξη φόρμας · Χωρίς API · Χωρίς χρέωση</text></g></svg>'
    target=ROOT/'frontend/public/demo'/f'sample-{index}.svg'
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(svg,encoding='utf-8')
source.write_text(json.dumps(fixtures,ensure_ascii=False,indent=2),encoding='utf-8')
(ROOT/'frontend/src/portfolio-fixtures.json').write_text(json.dumps(fixtures,ensure_ascii=False,indent=2),encoding='utf-8')
print('Created three original portfolio examples. Email labels retained in ignored private file.')
