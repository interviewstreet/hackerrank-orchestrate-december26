# AI interview practice • December 2026

1. **Agent ka kaam kya hai?** Har request ke liye decide karta hai ki kis ad ko kis audience aur placement mein kitna budget mile. Evidence weak ho toh paisa bacha sakta hai.

2. **Data kaise retrieve hota hai?** Python case ID se scopes aur campaign ID se brief leta hai. Delivery ID se SQLite mein outcome aur secondary reports jodta hai.

3. **Future leakage kaise roki?** Report ki date ko as_of se compare kiya. Baad ki reports inject karne par 500 ke 500 plans same rahe.

4. **Primary metric kya hai?** Client decide karta hai. Cost per outcome ke liye spend ko qualifying outcomes se divide karte hain. Zero outcomes par reliable cost estimate nahi milta.

5. **Secondary denominator kahan se aata hai?** Client ke metric wali report se. Agar 3 returns aur 60 eligible orders hain toh rate 5% hai. Clicks use karna galat hoga.

6. **Late results ka kya karte ho?** Pending outcome ko zero nahi maante. Kuch bounded cases mein worst-case secondary rate bhi limit ke andar hona chahiye.

7. **Saara budget kyun nahi lagaya?** Eligibility, caps aur evidence pehle check hote hain. Chhe cases mein poora budget hold hua. Har hold ki wajah alag check karni hai.

8. **Optimizer kaise kaam karta hai?** Chhoti candidate list ke priority orders try karta hai. Har order mein caps laga kar objective compare karte hain. Signed packages alag check hote hain.

9. **Greedy se kitna gain hua?** 354 requests mein multiple orders try hue. Independent LP se 471 decisions, enumeration se 21 reservations aur do packages check kiye. Eligibility aur historical response assumptions hain.

10. **Creative kaise dekha?** FFmpeg se served segments ke frames nikale. OCR, caption, CTA aur pehle se reviewed descriptions ko placement terms se match kiya. Sampling se short transitions miss ho sakte hain.

11. **Hash kya prove karta hai?** Media bytes aur timestamp se description ka link verify hota hai. Description sahi hai ya nahi, uske liye visual review chahiye.

12. **Kya live multimodal AI use hua?** Scored run offline tha. Model configuration missing thi, isliye pilot skip hua. Kuch approvals campaign-specific rules par depend karte hain.

13. **A/B winner kab declare karoge?** Random assignment, disjoint users, mature windows aur single change ka evidence chahiye. Is run mein primary significance establish nahi hui.

14. **Refill batch risky kyun hai?** Pehle exposed users dobara aa sakte hain. Independent assignment prove na ho toh batches separate rakhte hain.

15. **Fisher test kyun use hua?** Eligible binary secondary counts ke liye sensitivity check hai. Ye primary cost metric ki significance prove nahi karta.

16. **Clean retest ka design kya hai?** Sirf opening copy badlo. Users ko randomly do disjoint arms mein baanto. CTA, audience, placement aur spend same rakho. Dono windows settle hone par objective aur guardrail check karo.

17. **Deadline ka example?** Case 50 mein booking 30 January tak thi aur result 31 January ko maanga tha. Case 88 mein same test ke liye 33 dollars kam the. Case 459 mein fast slot ko har arm mein teen aur users chahiye the.

18. **Evaluator kitna independent hai?** Approval function ko dobara call nahi karta. Raw reports, hashes, captions, button aur timestamps se evidence check karta hai. Dono systems same visual descriptions use karte hain. Independent human audit baaki hai.

19. **483 PASS ka matlab kya hai?** 477 allocations aur 6 full holds local checks mein pass hue. 12 incomplete measurements, 4 roster issues aur ek visual ambiguity abhi open hain. Hidden score unknown hai.

20. **Sirf ek allocation kyun badla?** Gift shopper wali copy mein buyer kisi fan ke liye shopping kar raha hai. 14.418 seconds par product title bhi match hua. Late delivery 24/416 yaani 5.77% thi, limit 8% thi. Isliye $125 support hua. Purane evaluator ne is interpretation ko reject kiya. Delivery guarantee nahi di.

**Reproducibility note** — Clean OCR run mein saare 500 traces, CSV aur reports match hue. Hosted cost zero tha. Development chat cost unknown hai. Public examples development mein bhi use hue.
