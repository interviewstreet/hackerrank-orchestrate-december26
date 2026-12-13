from pathlib import Path as P
import shutil
shutil.copyfile('code/README.md','README.md')
p=P('code/requirements.txt')
if 'tesserocr' not in p.read_text():
 with p.open('a') as f:f.write('\nPillow==13.0.0\ntesserocr==2.13.0\n')
s=P('../interview_preparation.md').read_text('utf-8-sig')
s=s.replace('Saat cases','Chhe cases').replace('Kisi mein recorded objective greedy se better nahi tha. Global optimality ka proof nahi hai.', 'Independent LP se 471 decisions, enumeration se 21 reservations aur do packages check kiye. Eligibility aur historical response assumptions hain.')
s=s.split('18. **')[0]+"""18. **Evaluator kitna independent hai?** Approval function ko dobara call nahi karta. Raw reports, hashes, captions, button aur timestamps se evidence check karta hai. Dono systems same visual descriptions use karte hain. Independent human audit baaki hai.

19. **483 PASS ka matlab kya hai?** 477 allocations aur 6 full holds local checks mein pass hue. 12 incomplete measurements, 4 roster issues aur ek visual ambiguity abhi open hain. Hidden score unknown hai.

20. **Sirf ek allocation kyun badla?** Gift shopper wali copy mein buyer kisi fan ke liye shopping kar raha hai. 14.418 seconds par product title bhi match hua. Late delivery 24/416 yaani 5.77% thi, limit 8% thi. Isliye $125 support hua. Purane evaluator ne is interpretation ko reject kiya. Delivery guarantee nahi di.

**Reproducibility note** — Clean OCR run mein saare 500 traces, CSV aur reports match hue. Hosted cost zero tha. Development chat cost unknown hai. Public examples development mein bhi use hue.
"""
P('interview_preparation.md').write_text(s,encoding='utf8')

