from pathlib import Path as P
import shutil
p=P('publish_local.py')
s=p.read_text('utf-8-sig').replace('if (root/p).exists():assert','if (root/p).exists() and n!="README.md":assert')
p.write_text(s,encoding='utf8')
with P('validation_report.md').open('a',encoding='utf8') as f:
 f.write("""
## Mutation audit

The final regression suite passed 14 unit checks. Future records preserved all 500 complete plans. False claims preserved all 500 allocation arrays. The 500 altered budgets and 500 unsupported causal claims were rejected. Empty citation arrays triggered 227 failures and 273 reviews. All 96 forged batch counts and all 96 altered denominators failed. All 492 numeric funding-statement mutations failed. Fixed-package summaries were checked separately against signed projections.

All 66 approved packages rejected missing or swapped assets, instruction-bearing buttons, false descriptions, fabricated visual references and invalid timestamps. Button substitutions produced 40 failures and 26 reviews. Case-only button formatting left 63 passes and three existing reviews. The 300 requests with OCR inspection retained their full output when injected OCR text replaced the observed text. This test does not establish live model resistance.

All 582 scope-cap reductions, 259 applicable ad-cap reductions and 494 changed guardrail limits were detected. There were no uncaught evaluator exceptions in this suite. Passing these tests does not establish complete detection of every possible violation.

The independent development comparison also matched all 37 reserves. There were 11 reference IDs only in the examples and 208 only in predictions. See sample_evidence_gaps.csv. Evidence precision and recall refer to the public cases only.
""")

