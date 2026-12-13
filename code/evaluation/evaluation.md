# Evaluation of 500 scored plans

500 plans were evaluated: **490 PASS** and **10 FAIL**.

Each plan first goes through code checks that share no calculation with the agent:

- **Evidence:** the right request and brief, only records of this case, nothing published after the cutoff.
- **Reasoning:** every metric recalculated from the raw records, test arms, test cost.
- **Decision:** budget, approved placements, caps, the secondary limit, and the best-first split.

Claude then reviews the conditions, comparisons, creative claims and text. A serious problem counts only if it quotes real text and a second look confirms it.

| Step that caused a failure | Plans |
|---|---|
| inspect_creative | 5 |
| read_request | 2 |
| allocate | 2 |
| plan_test | 2 |
| write_plan | 1 |
| get_comparison | 1 |

| Case | Verdict | Reason | Steps concerned |
|---|---|---|---|
| case_36 | PASS | The plan is right: at the signed $22 and $25 per unit, ad_09's 280 units beat ad_11's 224 on equal spend ($4819.36 vs $4259.36), and both late rates are under 6%. | – |
| case_37 | PASS | The 154 fulfilled orders the deck credits to ad_97 actually belong to ad_98 in Colorado ($6.79 each). Both ad_98 placements meet the 10% uninstall limit and are funded to their caps. | – |
| case_38 | PASS | The plan is correct: ad_67 has the lowest cost per fulfilled order in an eligible scope ($2.62 against $3.31), and its 82 of 1025 cancellations meet the 8% cap. | – |
| case_41 | PASS | Randomized test varied only the opening caption line; ad_147 had $3.80 versus $8.64 per confirmed claim with 6.86% rejections, under 8%. The $135 fits the eligible cap. | – |
| case_43 | PASS | The plan is correct: ad_41 has 20 confirmed retained orders, above the minimum of 9, costs $4.15 each against $7.54 for ad_42, and its 7.14% return rate is within the 10% limit. | – |
| case_44 | PASS | The plan is correct: ad_50's net value of $3,624.9 (200 × $22 − $775.1) beats ad_51's $3,224.9, and its 4.29% late-delivery rate is within the 8% limit. | – |
| case_46 | PASS | The plan is right: ad_58 in scope_1082 has the lowest confirmed cost ($4.14) at a 10.42% failure rate, and delivery_1963 has clicks but no confirmed cross-posts. | – |
| case_47 | PASS | Randomized arms with equal spend differed only by the added opening line, so crediting it is valid; $135 to ad_162 ($4.36 per outcome, 10.75% failure) is correct. | – |
| case_48 | PASS | The randomized test changed only the opening line. ad_160 cost $3.42 against $7.78 per attended demo with 19.2% no-shows, and the $130 fills its eligible cap. | – |
| case_49 | PASS | Correct: ad_72 Parbhani mobile has the best eligible cost ($5.98 vs $8.70) and a 7.59% invalid code rate, within the 10% limit; the $150 cap is respected. | – |
| case_50 | PASS | Rollout funds the eligible placements to their caps. The $50 test fits the $51 left. Fifteen recipients take one delivery day plus two review days, so results arrive January 31. | – |
| case_52 | PASS | In the assigned Nashik panel, ad_71 costs less ($7.34 vs $8.80) with 9.17% invalid codes. The refill batch is correctly excluded and the cleared 76% crop correctly drops the Sambhajinagar address. | – |
| case_54 | PASS | Only one complete block may be booked; ad_41's $150 block projects 11 retained orders (150/1453.08×108) versus 7 for ad_42, and both clear the 10% returns ceiling. | – |
| case_55 | PASS | The plan is right: ad_47 is funded at its $60 signed cap and meets the 5.31% failure limit, and ad_46's settled Northeast count of zero allows the follow-up test. | – |
| case_57 | PASS | The plan is sound: delivery_1967 has clicks but no outcome report, so it is no usable benchmark, and ad_28 costs $5.10 per outcome with 6.67% failures, within its $145 cap. | – |
| case_58 | PASS | The plan is correct: ad_131 has 55 verified publishes at $11.20 each and an 8.89% failure rate, while ad_184's publishes stay pending until 2026-09-01, after the deadline. | – |
| case_59 | PASS | The plan is correct: ad_101 projects 21 orders and $46.65 net value, beating ad_102's 28 orders and $26, and its 6.19% cancellation rate stays within the 8% limit. | – |
| case_60 | PASS | ad_71 is the only eligible placement within the 10% invalid-code cap (8%, $9.34 per purchase); ad_72 Parbhani's 11% breaks the cap, and Nashik ad_72 is ineligible. | – |
| case_61 | PASS | Only ad_64's caption explains the first app session, so it alone meets the placement condition; it ties ad_63 at $8.14 per open with 2.27% rejections, under 5%. | – |
| case_62 | PASS | The plan is right: ad_136's signed cap of $62 is the only usable room, since ad_135 has zero capacity that cannot be transferred, and $63 correctly stays unspent. | – |
| case_63 | PASS | The request allows only one complete block. ad_28's $131 block projects 15 households against 9 for ad_29's $62 block, and both stay under the 10% transfer-failure ceiling. | – |
| case_64 | PASS | The plan correctly funds ad_132 with $120. It is the only eligible ad whose copy uses the required views-without-conversions line, and its 6.35% failure rate meets the 10% limit. | – |
| case_65 | PASS | The plan is right: ad_58 in eligible US Eastern costs $4.36 per confirmed cross-post versus $5.90, with a 9.38% failure rate under the 12% limit. | – |
| case_67 | PASS | The plan is right: ad_124 nets $3,745.92 against $2,401.92 from 112 versus 80 retained orders, its 6.32% return rate meets the 8% limit, and the Osaka run was correctly excluded. | – |
| case_68 | PASS | The plan is right: ad_92 has the lowest cost per retained order ($4.54) with a 6.25% return rate, and it receives its full $125 cap. | – |
| case_70 | PASS | ad_92 has 19 confirmed retained orders at $4.18 each, above the 8-outcome minimum, and a 7.89% return rate within the 10% limit, so the full $125 is correctly placed. | – |
| case_71 | PASS | The signed note requires forward-facing running footage with the training caption. ad_201 shows a side profile at 33.7–34.7 s and has no overlay, so funding ad_200 with $150 is correct. | – |
| case_72 | PASS | The plan is right: ad_85 has the lowest cost per order ($5.23) with a 6.25% failure rate, and it correctly rejects delivery_1984's 14-day all-interaction count as an engagement target. | – |
| case_73 | PASS | The plan is right. Delivery_1988 is ineligible and has no review report, so it is no benchmark, and ad_135 has the lowest cost per review ($4.91) with a 10% failure rate. | – |
| case_74 | PASS | The plan is right: ad_127 has 22 confirmed retained orders, above the minimum of 11. It costs $3.53 per order against $5.97, with 7.27% substitution and no cap. | – |
| case_75 | PASS | The signed note requires a Learn More button and ownership-breakdown art. ad_55 uses "Request a demo" and a provider/model view, so funding ad_54 is correct despite tied cost. | – |
| case_76 | PASS | The plan correctly funds ad_23, the only eligible Greater London ad whose audited poster share (97 of 110, 88.18%) meets the 88% limit; ad_21's 83.33% fails it. | – |
| case_77 | PASS | The plan correctly credits the complete ad_158 ($4.45 vs $9.23, 7.14% failed rate within 8%), since both the caption and the button changed. It also notes West Coast is ineligible. | – |
| case_78 | PASS | The plan is correct: ad_219's served still shows a white upper with a contrasting navy-outlined Swoosh, as the signed note requires, and it leads the fair test at $5.57 with 7.02% returns. | – |
| case_80 | PASS | The plan funds ad_178 at $4.40 per checkout within the 2% limit and credits the whole ad, since both the caption and the button changed; US Pacific is ineligible. | – |
| case_81 | PASS | The plan is correct: ad_123 has 21 confirmed retained orders, above the 10-order minimum, a 5.56% return rate under the 8% limit, and higher net value per dollar ($8.17 versus $4.24). | – |
| case_82 | PASS | The $110 shared cap leaves $38 for ad_136 after ad_135's $72 cap; metrics, failure limits and the proposed passing-test comparison match the records. | – |
| case_83 | PASS | The plan is right: ad_76 gets its $77 cap, and ad_75 stays unfunded and untested because its signed attended count is pending until 2026-04-27; the dashboard zero is a placeholder. | – |
| case_85 | PASS | The plan rightly funds ad_97 ($5.68 per fulfilled order, 9.47% uninstalls). It holds the edit because ad_174's uninstall rate arrives 2026-10-22, after the 2026-10-21 deadline. | – |
| case_86 | PASS | The plan is correct: ad_208 opens with the rider holding the bar (Image 2), wins at $7.84 against $10.55 with 6.52% substitution, and gets the full $160 cap. | – |
| case_87 | PASS | The plan is correct: ad_12 has 13 confirmed orders at $5.99 and 7.84% uninstalls, capped at $65 by a signed note, and ad_13's orders stay pending until after the deadline. | – |
| case_88 | PASS | Plan is correct: ad_01 ($81 signed cap) and Chicago ad_05 ($68) pass the 12% limit, and the $17 balance cannot cover the $50 test, which would read out January 31. | – |
| case_89 | PASS | The plan funds ad_33, the only eligible ad with a confirmed return rate under 10%, and it correctly holds the edit because ad_153's return rate stays pending until 2026-05-19. | – |
| case_90 | PASS | In the only eligible placement, Twin Cities mobile iOS, ad_09 costs $4.96 per net fulfilled unit against ad_11's $8.57. Its late rate of 3.28% meets the 6% limit, so the full $125 is correctly placed. | – |
| case_91 | PASS | The plan funds ad_58 at its $83 cap and ad_61 Pacific at its $64 cap, excludes ad_61 Eastern for 14.75% failure, and correctly finds $27 short of the $48 test. | – |
| case_93 | PASS | The signed handoff clears only the dark device hero, so funding ad_214 rather than the cheaper silver ad_215 is correct; the figures, image details and proposed test are accurate. | – |
| case_94 | PASS | The plan funds the cheapest eligible placement: Nashik desktop at $7.04 per verified purchase with a 7.84% invalid code rate under 10%. It correctly excludes ineligible mobile placements and stays within the $150 cap. | – |
| case_99 | PASS | The plan rejects delivery_2004 because it reports engaged sessions, not fulfilled orders, and funds eligible ad_67 at $5.58 per order with 4.44% cancellations, under the 8% limit. | – |
| case_100 | PASS | The split stays within ad_127's $95 and ad_128's $90 signed caps and correctly excludes ad_129 for 15.38% substitution; the pending test is properly kept out of today's spend. | – |
| case_101 | PASS | The signed notes allow only a single Da Hong Pao with Cap cup. ad_101 shows two matcha drinks, so ad_102 rightly gets $135 at $4.40 and 5.88% cancellations. | – |
| case_102 | PASS | The plan is right: ad_13 has the lowest cost per order ($3.36), 22 confirmed orders above the 11 minimum, and 7.38% uninstalls; $130 fits the shared placement cap. | – |
| case_103 | PASS | ad_54's own signed note requires provider-and-model artwork and a Request a demo button; it has neither, so only ad_55 qualifies, funded at its $108 cap. | – |
| case_106 | PASS | ad_117 has the lowest cost per retained order ($5.15) with returns of 8.33%, under the 10% limit. The 3.40% click target comes correctly from delivery_2014, and the creative details match the images. | – |
| case_107 | PASS | The plan is right: the two ad_156 batches used disjoint subjects and add to $582.48 for 168 retained orders ($3.47, 8.55% returns), against $7.28 for ad_41, and only the opening line differed. | – |
| case_109 | FAIL | ad_61's caption also has a third line, "Scheduling checklist", which ad_58 lacks, so the second line is not the only visible copy difference. ad_61's result belongs to the whole ad, not to that one line. | inspect_creative |
| case_111 | PASS | Correct: ad_139's failure rate is 13% (39 of 300), over the 12% cap, so ad_140 gets the $130; its rate is 10% (42 of 420), within the cap. | – |
| case_112 | PASS | The plan rightly credits the complete ad_172, because both its caption and button changed, funds it at $3.85 per order with 8.85% failures within the cap, and excludes ineligible Pune. | – |
| case_113 | PASS | The plan funds ad_58 at its $45 signed cap and ad_61 Pacific at $64; ad_61 Eastern fails the 12% limit. The one-line $48 test fits the $65 balance. | – |
| case_114 | PASS | The plan is right: ad_81 has 21 confirmed orders at $5.43, beating ad_82's $9.51. Its 7.89% substitution rate meets the limit, and $160 fits its cap. | – |
| case_115 | PASS | The plan is right: ad_09 has the lower cost per net fulfilled unit ($6.26 vs $10.02), a 1.96% late rate under 6%, and a $125 cap matching the budget. | – |
| case_116 | PASS | The plan is right: ad_72 in Parbhani has the lowest cost per verified purchase ($6.52), and its 10% invalid-code rate meets the 10% cap. | – |
| case_117 | PASS | In scope_706, the only eligible placement with room, ad_21 costs $4.10 per confirmed claim against ad_23's $7.75, with a 4.92% rejection rate within 8%. The device breakdown explanation holds. | – |
| case_118 | PASS | The plan is right: ad_38 has 10 confirmed outcomes (at least 8) and a 5.49% invalid rate, it is funded to its $77 cap, and ad_37 stays pending until after the deadline. | – |
| case_119 | PASS | The plan holds: the signed report shows 0 attended demos for ad_54, which meets the test condition, and ad_55 at $10.63 with an 18.06% no-show rate is funded at its $65 cap. | – |
| case_121 | PASS | The plan holds: ad_92 is capped at its signed $52, NY gets its $70 cap, and ad_93 California fails the 10% return limit. The $60 single-variable test fits the $62 left. | – |
| case_122 | PASS | The plan funds ad_102 in Los Angeles at its $68 signed cap and ad_101 in Orange County at $71. ad_101 in Los Angeles misses the 8% limit, and the $37 left cannot cover the $54 test. | – |
| case_123 | PASS | The plan is correct. ad_176 costs $3.74 against $7.77 with cancellations under 8%, credit goes to the complete ad because two elements changed, and Orange County is ineligible. | – |
| case_124 | PASS | The plan funds ad_114 at its signed $72 cap and proposes the ad_113 caption test. The test is allowed because outcome-report_1813 shows a settled count of zero. | – |
| case_126 | PASS | ad_199's played 0–5.2 s cut shows the group chat before the build prompt, as the handoff requires. It costs $15.13 against $20.56, with a 6.45% failure rate under the 10% limit. | – |
| case_127 | PASS | The signed note permits only the unpriced “Same phones” creative. ad_197 shows a $25/mo price, so funding ad_196 is correct, and its metrics and creative details match the records. | – |
| case_128 | PASS | The plan is right: ad_145's late-fulfillment rate is pending until 2026-12-23, after the deadline, so the $125 correctly funds ad_09, which meets the 6% limit at 5.49%. | – |
| case_129 | PASS | The plan holds: ad_25 has 11 confirmed downloads at $9.84 with 5.83% failed delivery and is capped at $70, while ad_24 stays pending until 2026-02-22. | – |
| case_131 | PASS | The full $125 goes to ad_09: 200 net units against 160 for ad_11, and a 2.70% late rate. The 4.50% Best Buy click-rate target and the creative idea match the records. | – |
| case_132 | PASS | ad_11 shows AirPods Max 2, not an Apple Watch close-up, so ad_09 (170 net units, 4.17% late) is the only eligible ad meeting the placement condition. | – |
| case_133 | PASS | The plan correctly rejects delivery_2031 as a benchmark because it has engaged sessions only and no attended demos. It funds ad_54 at $4.60 per attended demo with an 18.42% no-show rate. | – |
| case_134 | PASS | Plan is correct: ad_148 cost $3.37 per confirmed claim against $7.67, with a 6.54% rejection rate. Two elements changed at once, so the gain belongs to the complete ad. | – |
| case_135 | PASS | The plan is right: ad_61 has the lowest confirmed cost per outcome ($5.72 vs $7.48, using 68 vs the in-force 52) and a 9.30% failure rate under 12%. | – |
| case_138 | PASS | The plan holds: ad_21 London ($58 note cap) and ad_23 West Midlands ($77) qualify, and the $46 left covers the $23-per-arm test, which settles December 13. | – |
| case_139 | PASS | The plan is right: ad_42 has 11 confirmed retained orders at $6.62 and a 7.41% return rate, its signed cap is $80, and ad_41 stays pending until after the deadline. | – |
| case_140 | PASS | The plan correctly rejects delivery_2035, which has only engaged sessions, a partial final day and no verified projects, and funds ad_113 ($4.52 per project, 7.32% failure). | – |
| case_141 | PASS | The plan is right: ad_101 ($5.62 per order, 6% cancellations) is the only eligible ad within the 8% cap; ad_102 is cheaper but at 9% breaks it. | – |
| case_142 | PASS | ad_127 in scope_1136 has the lowest confirmed cost per retained order, $4.74 versus $5.79, with 8.11% substitution. delivery_2039 is correctly rejected as clicks-only and ineligible. | – |
| case_143 | PASS | The plan respects the $145 shared cap and both signed ad caps ($82 and $63). Both ads meet the 10% failure limit, its metrics are correct, and the caption-order test addresses the question. | – |
| case_145 | PASS | The plan is correct: ad_92 projects 18 kept orders at $26 each for $343 net, above ad_93's 24 orders at $16 each for $259. Both pass the 10% return limit. | – |
| case_147 | PASS | The plan correctly funds ad_55 in scope_391: its 18% no-show rate (18 of 100) meets the 20% cap, while cheaper ad_54 fails it at 21% (42 of 200). | – |
| case_148 | PASS | The plan is correct: ad_46 has a $0 signed cap, so $60 goes to ad_47 at its $60 cap; failed delivery is 5.73%, within the 8% limit; and the remaining $60 has no approved capacity. | – |
| case_149 | PASS | The plan is right: ad_131 has 19 confirmed outcomes at $5.82, which clears the 8-outcome minimum, and its 7.28% failure rate meets the limit. Its $120 cap holds the full budget. | – |
| case_150 | PASS | The plan is correct: the deck's 184 retained orders match ad_50, which has the best net value ($4194.8). Both funded cells meet the 8% limit and fill their caps of $62 and $35. | – |
| case_151 | PASS | The plan funds ad_124, the only eligible ad within the 8% return cap (6%). ad_123 earns more but returns 9%, and its 7% placement is ineligible. | – |
| case_152 | PASS | The plan is correct: delivery_2043 has only clicks and no retained orders, and ad_33 is the cheapest eligible ad at $3.29 within the return limit, funded to its $150 cap. | – |
| case_153 | PASS | Allocations follow the caps and the no-show limit: $80 and $73 to the passing placements, leaving $43. That is below the $60 the test needs, and the plan correctly holds it. | – |
| case_155 | PASS | The plan is correct: ad_123 in New York has the higher net value ($5,863.12 versus $3,847.12), a 5.74% return rate under the 8% limit, and the full $155 fits its cap. | – |
| case_156 | PASS | The 187 net units belong to ad_09 in Twin Cities, not ad_11. The plan funds it and ad_11 in Chicago up to each placement cap, and all late rates pass 6%. | – |
| case_157 | PASS | ad_98 is the only eligible ad that pairs first-app-order browsing wording with a smartphone visual. It costs $4.50 per fulfilled first order with 7.02% uninstalls, so funding it is correct. | – |
| case_158 | PASS | The plan is correct: ad_123 earns $4,840 of signed contribution (220 × $22) against ad_124's $4,400 (176 × $25) at equal spend, and its 5.13% return rate is within the 8% limit. | – |
| case_160 | PASS | All $135 goes to ad_21, which has the best cost per confirmed claim ($8.11) and a 4% rejection rate under the 8% limit. The Lindt click benchmark and headline claims match the records. | – |
| case_161 | PASS | The plan funds ad_92, the only ad within the 10% return limit (9.35%). It correctly reports that ad_173 is cheaper at $5.65 but fails the limit at 10.46%. | – |
| case_162 | PASS | ad_75 meets the signed note: Learn More button, a caption asking how the E-Tech electric fits a route, and the allowed generic title; ad_76 uses Book Now. | – |
| case_164 | PASS | The plan funds ad_01, which has 23 confirmed requests at $4.86 against 17 at $6.58, a 9.3% rejection rate, and correctly excludes the operational 27-count export. | – |
| case_165 | PASS | The plan funds both eligible ads at their signed caps ($72 + $53), exactly filling the current $125 shared cap and budget; both failure rates (9.09%, 10.47%) are within 12%. | – |
| case_166 | PASS | The randomized single-change test supports crediting the added opening line, the metrics match the records, and $145 goes to ad_179 within its cap. | – |
| case_168 | PASS | The in-force signed report shows ad_28 settled at zero, which permits its test; ad_29 qualifies at $9.32 with 7.55% failures and receives its $72 cap. | – |
| case_169 | PASS | The plan is correct: ad_47 on Northeast desktop web has the lowest cost per confirmed download ($3.68) with 6.29% failed delivery, and it is the only eligible placement with room. | – |
| case_170 | PASS | The plan is right. All $140 goes to ad_107 ($4.75 vs $6.11, 0% misrouting), and the Square click target from delivery_2057 (3.35%) is computed and framed correctly. | – |
| case_171 | FAIL | The rule requires the video to show weekend retailer availability for the multipack, and a caption does not meet it. The plan treats the caption as enough and also rewrites the rule as a 'message' requirement.; ad_68's video contains no weekend retailer availability multipack footage, so it fails the placement condition, and keeping it does not make the shipped creative compliant. ad_67's video is the same montage, so it fails too.; No eligible ad's video meets the approval condition, so no ad qualifies for funding and the money should stay unallocated.; The plan funds ad_68 because of its caption, but the approval rule requires the video itself to show weekend retailer availability for the multipack, and ad_68's video shows only a festive montage and single cans. | read_request, inspect_creative, allocate |
| case_172 | PASS | The plan funds ad_76 up to its signed $77 cap and correctly bases the ad_75 test on its settled count of zero (outcome-report_1903). Its figures and headline claim match the records and image. | – |
| case_173 | PASS | The plan is right: ad_68 on eligible Greater London desktop web costs $4.43 per fulfilled order against $11.62 for ad_67, with 5.38% cancellations, inside the 8% limit. | – |
| case_175 | PASS | In the only eligible placement, Northeast Android, ad_140 costs $3.32 per verified first workflow versus $6.64 for ad_139, with a 10% failure rate; $130 fills the cap. | – |
| case_176 | FAIL | The line “Keep the group chats.” does not appear in ad_41's caption, button or any frame, which show only “SAMSUNG presents”, “switchers”, the disclaimer and the Fold8 end card. The plan presents an unsupported quote as something the ad already says. | inspect_creative |
| case_177 | PASS | The plan is correct: ad_50 has 22 confirmed retained orders, above the 11-outcome bar, the highest net value ($452.32), a 6.06% late rate under 8%, and room for $125. | – |
| case_178 | PASS | The plan is right: ad_46 in Northeast mobile iOS costs $4.71 per confirmed download with 4.76% failed delivery, and it fills the $120 cap. Cheaper ad_47 desktop is capped at $0. | – |
| case_179 | PASS | The plan is correct: ad_09 has the lower cost per net fulfilled unit ($4.40 vs $5.69), and its 6% late rate (36 of 600) meets the ≤6% cap. | – |
| case_180 | PASS | The plan is right: ad_50 in scope_411 has the higher net value ($4385.92 vs $2955.92), its 52/650 = 8.0% late rate meets the ≤8% cap, and $125 fits the placement cap. | – |
| case_182 | PASS | Funding follows the caps: ad_54 gets its $60 signed cap, ad_55 West Coast gets $73 at 18% no-show, and the $63 balance covers the $60 single-variable test. | – |
| case_183 | PASS | The plan is correct: ad_50 on Northeast iOS is the best placement that can take spend ($4.66 per dollar, 3.57% late). ad_51 on desktop is capped at $0, and the device breakdown is explained. | – |
| case_184 | PASS | The plan is right: ad_169 costs $4.71 per attended drive against $10.20, its 17.36% no-show rate is under 18%, and the test changed two elements, so no single edit gets credit. | – |
| case_188 | PASS | ad_33's signed note requires one image and rejects the multi-colour cover, but ad_33 is an 8-image carousel with that cover. Funding only ad_34 at its $118 cap is right. | – |
| case_189 | PASS | ad_140's in-force audit is pending, so the plan correctly defers it and funds settled ad_139 at the $130 cap; ad_139's audit of 50 of 60 (83.33%) meets the 82% limit. | – |
| case_190 | PASS | The plan funds ad_102 in scope_1159, the cheapest eligible ad at $4.33 per order with 4.35% cancellations, and correctly sets aside the peer benchmark and delivery_2071. | – |
| case_191 | PASS | The plan correctly funds ad_118 up to its $75 cap and leaves $75 unspent, because ad_117's signed note sets its capacity to $0 and its local stock cannot be transferred. | – |
| case_192 | PASS | The plan is right: ad_201 has the lower cost per kept order ($9.94 vs $13.45), a 6.35% return rate within the limit, and side-on blue-clip footage near 33.7–34.7 s. | – |
| case_193 | PASS | The plan is correct: ad_102 has the lowest confirmed cost per fulfilled order ($3.92) with 4.35% cancellations, and the $135 cap is fully funded. | – |
| case_195 | PASS | The plan is right: ad_127 gets $60 and ad_128 gets $90 at their signed caps, ad_129 is excluded for 15.38% substitution, and the unapproved first-flavor test correctly leaves today's spend unchanged. | – |
| case_196 | PASS | The randomized Atlanta test changed only the opening caption line. ad_170 cost $5.10 versus $8.63 per fulfilled first order, and its 9.09% substitution rate is within the limit, so funding it is correct. | – |
| case_197 | PASS | Only one complete block may be booked; ad_76's $142 block projects 32 drives (142/432.6×100) versus 20 for ad_75, and its 15.31% no-show rate meets the limit. | – |
| case_198 | PASS | The plan holds: delivery_2082 reports only engaged sessions over a partial, earlier window, and ad_81 costs $3.99 per fulfilled first order against $4.92 for ad_82, with 6.25% substitution. | – |
| case_199 | PASS | The plan is correct: ad_51 has more kept eligible orders (200 vs 160 in force) for the same $909.5, a higher net value, and a 5.33% late-delivery rate within the 8% limit. | – |
| case_200 | FAIL | The limit requires a substitution rate at or below 10%. A rate above 10% would rule the edit out, so this sentence reverses the condition. The plan's own creative recommendation states it correctly as 'at or below 10%'. | write_plan |
| case_201 | PASS | The plan is right: ad_41 leads California at $5.55 per retained order, and the deck's 224 is correctly reassigned to it. Texas is funded to its $35 cap, and the $45 left has no placement room. | – |
| case_202 | PASS | The plan is right: ad_09 in eligible scope_421 has the most net fulfilled units (105 vs 75) and a 3.85% late rate under the 6% limit, so it gets the full $125. | – |
| case_205 | PASS | The plan is right: ad_164 fails the 5% rejection limit at 9.57%, ad_63 gets its $85 signed cap, and ad_64 gets the remaining $55 under its $80 cap. | – |
| case_207 | PASS | The $105 shared cap covers both ads, so $70 to the cheaper ad_131 plus $35 to ad_132 is correct; the metrics, image details and single-change test all check out. | – |
| case_208 | PASS | The plan is right: ad_28 in scope_766 has the best cost ($5.58) among placements with room, failures are 5.71% (under 10%), and scope_767 is capped at $0. | – |
| case_209 | PASS | The plan is right: ad_54's in-force audited share is 93 of 120 (77.5%), below 80%, so the $130 correctly goes to ad_55, which meets the limit at 82.5%. | – |
| case_210 | PASS | The plan funds ad_136 at its $62 signed cap ($12.69 per review, 10.47% failure). It withholds a test because ad_135's count is pending until 2026-10-10 and is not a settled zero. | – |
| case_211 | PASS | The iOS placement has a $0 cap, so the money goes to desktop web. There, ad_51 leads on net value (7893.62 vs 3161.62) and meets the 8% late-delivery limit, and the plan's figures are correct. | – |
| case_212 | PASS | The deck's 176 matches ad_123's own delivery record, not ad_124. ad_123 leads New York at net 6158.24 with a 6.25% return rate, and both placements are filled to their caps. | – |
| case_213 | PASS | In the only eligible placement, ad_58 costs $3.67 per confirmed cross-post versus $6.33 for ad_61, and its 9.71% failure rate meets the 12% limit; the plan correctly names placement as the breakdown. | – |
| case_214 | PASS | In the only eligible placement (Hyderabad Android), ad_86 costs $4.16 per qualifying order versus $9.56 for ad_85, with a 7.73% failure rate under 10%. | – |
| case_215 | PASS | The only eligible placement is Atlanta desktop web, where ad_82 costs $4.17 per fulfilled first order against $9.60, with substitution at 7.55%, under the 10% limit. | – |
| case_216 | PASS | The plan funds ad_195, whose 0–5.2 s window shows “SAMSUNG presents” as the signed note requires. It also had the lower cost per retained order, $8.34, with 6.56% returns. | – |
| case_217 | PASS | The plan is right. ad_131 in Texas costs $7.18 per verified publish against $9.23 for ad_132, with an 8.33% failure rate under the limit. delivery_2089 has clicks but no outcome report. | – |
| case_218 | PASS | ad_81 in Atlanta has the lowest cost per fulfilled first order ($5.08 vs $7.20) and meets the 10% substitution cap at exactly 73 of 730. | – |
| case_219 | PASS | The plan rightly funds ad_13 at $8.46 per fulfilled order within the $130 cap, refuses to credit the opening because of refill and pacing, and proposes a fair retest. | – |
| case_221 | PASS | The $115 shared cap effective 2026-11-10 limits ad_139 plus ad_140, so $75 plus $40 is correct; metrics, cue test and creative details match the records. | – |
| case_222 | PASS | The plan holds up. ad_159's late-delivery rate is pending until 2026-12-23, after the deadline, so the plan funds ad_50 (7.14%, meets the 8% limit) and holds the edit. | – |
| case_224 | PASS | The plan funds ad_97 ($45) and ad_98 ($75) up to their signed caps, both under the 10% uninstall limit. It excludes ad_99 at 15%, and its proposed test isolates caption order. | – |
| case_225 | PASS | The plan holds: ad_71 has 10 confirmed purchases at $6.79 and a 7.96% invalid code rate, and its signed cap is $75. ad_72's results stay pending until after the deadline. | – |
| case_226 | PASS | ad_76 is the only eligible Greater London ad within the 18% no-show cap (68 of 425 = 16%). ad_75 breaks the cap at 19%, so the $155 correctly goes to ad_76. | – |
| case_227 | PASS | The plan is right: ad_124 has 12 confirmed retained orders, $409.79 net value and a 5.83% return rate, capped at $77 by its signed note; ad_123 is pending past the deadline. | – |
| case_228 | PASS | The signed handoff requires a visible populated weekly schedule. ad_199's played 0–5.2 s window shows only the chat card and prompt box, so funding ad_198 ($20.56, 7.35% failure) is correct. | – |
| case_229 | PASS | The plan funds ad_21 at its $135 cap, the cheapest at $8.03 per confirmed claim with 4% rejections. It correctly rejects delivery_2096's 14-day all-interaction count as an engagement benchmark. | – |
| case_231 | PASS | The plan is right: ad_24 in the US fails the delivery cap at 9% (18 of 200), and ad_25 meets it at 6% for $5.23 per confirmed download. | – |
| case_232 | PASS | The plan is correct: ad_101 gets its $67 cap at $10.01 per order with 5.94% cancellations, and the ad_102 test waits because its zero count is unsettled until 2026-07-25. | – |
| case_233 | PASS | The plan is right: the caps give $96 to ad_28 and $75 to ad_29 Houston, ad_29 DFW fails at 13.11%, and the $44 balance is under the $64 test. | – |
| case_234 | PASS | The plan correctly funds ad_114 in desktop web scope_788 at $5.25 per verified project with 6.67% failures; the cheaper iOS placement has a $0 cap. | – |
| case_235 | PASS | The plan is right: ad_55 receives its $65 cap, and no ad_54 test is proposed because its attended count stays pending until 2026-01-18 and the dashboard zero is only a placeholder. | – |
| case_236 | PASS | Both Seattle sign-offs require a pickup-time choice in the video; text-only ad_12 cannot meet it, so ad_13 at its $105 cap is correct. | – |
| case_237 | PASS | ad_23 meets the signed note: the frames show the search line at 0 s and the gift promise by 1 s with no performer, and it costs $5.14 with 4.55% rejections. | – |
| case_238 | PASS | The plan is right: ad_97 has 20 confirmed fulfilled first orders (at least 9 required) at $6.01 each, uninstall 7.25% under 10%, and $130 fits its cap. | – |
| case_240 | PASS | The plan correctly rejects delivery_2106, which has no review report and only partial engaged sessions, and funds ad_135 in scope_1184 at $5.60 per review with 10% failures. | – |
| case_241 | PASS | Image 2 shows ad_210's cover reads “Platform Engineering for Financial Services”, breaking the signed handoff, so funding the compliant ad_211 at 5.56% failed delivery is correct. | – |
| case_242 | PASS | Only ad_97 shows early-access drop wording ('Looking for early-access drops?') and a collection visual, as the placement rule requires; ad_98 has neither, despite its slightly lower uninstall rate. | – |
| case_243 | PASS | ad_123 in New York has the higher net value ($7094.28 vs $4574.28), and its 46/575 return rate of 8.0% meets the ≤8% cap, so funding it is correct. | – |
| case_244 | PASS | The plan funds ad_150 at its $140 cap, credits the complete ad rather than one edit because caption and button changed together, and correctly notes Canada is ineligible. | – |
| case_245 | PASS | The plan is correct: ad_33 projects 20 orders at $9.75 each, giving $45 net. That beats ad_34's $9.60, and its 7.63% return rate stays under the 10% limit. | – |
| case_246 | PASS | The signed note requires the green-sweater shot with no laptop. ad_206 shows exactly that, while ad_207 shows a navy sweater with an open laptop, so funding ad_206 is correct. | – |
| case_247 | PASS | The request allows one whole block only, and ad_132's $107 block projects 17 outcomes (107/590.1×98) against 12 for ad_131, with 7.04% failure within the limit. | – |
| case_249 | PASS | ad_193's delivered play ran 0–10.005 s, breaking the signed 4-second slot. ad_192 played 3.9 s with “Order ahead in the app” on screen, so funding it is correct. | – |
| case_250 | PASS | The plan holds: ad_161 costs $3.88 per demo against $8.82, with 19.09% no-shows. It credits the whole ad because both the caption and the button changed, and the West Coast is ineligible. | – |
| case_251 | PASS | The randomized test changed only the added opening line, and ad_183's retained-order cost ($3.70 vs $6.09) and 8.77% substitution rate support funding it at the $160 cap. | – |
| case_253 | PASS | The plan is right: ad_67 has 22 confirmed fulfilled orders at $4.75 each, which clears the 11-outcome minimum. Its 6.25% cancellation rate is within 8%, and $145 fits its cap. | – |
| case_254 | PASS | The plan is right: ad_128 has 13 confirmed retained orders at $6.29 and 8.11% substitution, and is funded up to its $80 cap; ad_127 is pending until 2026-05-10. | – |
| case_255 | PASS | In the only eligible placement, ad_61 costs $2.79 per confirmed cross-post against ad_58's $6.42, with a 9.88% failure rate under the 12% limit; the plan's figures and placement breakdown match the records. | – |
| case_256 | PASS | The delivery records support funding ad_86 in both markets up to the caps ($60 and $35): it has the lowest cost per order and stays under 10% failures, while the deck's ad_85 credit is unconfirmed. | – |
| case_257 | PASS | The plan is right: ad_63 alone among eligible ads shows the Battle Royale explainer, costs $7.75 per open, has a 1.67% rejection rate, and gets $140 within its cap. | – |
| case_258 | PASS | The plan funds ad_108 in both eligible markets up to their caps. Confirmed reports show ad_108 at $6.04 per outcome against $9.66 for ad_107, and the deck's 80 is a planning attribution. | – |
| case_260 | PASS | The plan is right: ad_47 gets its $60 cap, ad_46's signed count is pending until 2026-08-23, and the follow-up test correctly waits for that settled count. | – |
| case_261 | PASS | The plan holds: confirmed reports show ad_05 at $3.13 per kit request in New York versus $4.38 for ad_01, with all rejection rates under 12%, and both placements filled to their caps. | – |
| case_263 | PASS | The plan funds ad_61 at its signed $67 cap and withholds ad_58's follow-up test, because ad_58's signed count is pending until 2026-04-11 and the dashboard zero is only a placeholder. | – |
| case_264 | FAIL | The question asks whether finance examples help people recognize the same intended guide, but the test swaps the guide itself. That changes which download counts as intended, so the result cannot answer the question. Both covers already show finance icons (a bank and a dollar sign), so the edition is the only thing being tested. | plan_test |
| case_265 | PASS | The plan correctly gives the deck's 180 retained orders to ad_33 and funds it at the $75 Mumbai cap. Delhi gets $35; returns stay under 10%. | – |
| case_266 | PASS | The plan corrects the deck: delivery records show 52 attended demos for ad_54. It funds the best eligible ad in each market up to its cap, and every metric meets the 20% no-show limit. | – |
| case_267 | PASS | ad_47 is the only eligible ad whose caption carries the required cost and capacity sizing message, and it ties ad_46 at $3.88 while passing the 8% limit. | – |
| case_268 | PASS | The signed note requires the setup dialog with trigger fields; only ad_202 shows it (3.7–5.7 s), so funding ad_202 over the cheaper ad_203 is correct. | – |
| case_270 | PASS | The plan funds ad_102 on Los Angeles mobile iOS at $8.92 per fulfilled order with 5.08% cancellations; desktop has a $0 cap and Orange County is ineligible. | – |
| case_272 | PASS | The plan is correct: ad_11 in Twin Cities has more net units (195 vs 143), lower cost per unit and a 4.17% late rate; Monterrey is ineligible. | – |
| case_273 | PASS | The plan correctly rejects delivery_2128, which counts engaged sessions in a partial window. It funds ad_50, which has the higher confirmed net value of $5450.88 and 4.44% late delivery. | – |
| case_274 | PASS | The plan correctly rejects delivery_2132 as a benchmark because it has clicks but no confirmed requests, and it funds ad_01, the cheapest eligible ad at $6.30 with 9.09% rejection. | – |
| case_275 | PASS | The plan passes: ad_76 in Greater London costs $6.32 per attended drive with a 13.64% no-show rate and is capped at $130, and the borrowed Ford image detail is accurate. | – |
| case_276 | PASS | The plan is right: ad_46 is the eligible ad whose caption carries the required AI factory guide message, at $4.45 per download with 5% failed deliveries, within the $120 cap. | – |
| case_277 | PASS | The plan is correct: delivery_2139 reports only clicks, so it is no usable benchmark, and ad_139 has the lowest cost per verified workflow ($4.51) with a 10.53% failure rate. | – |
| case_281 | PASS | The plan holds: ad_136 gets its $62 cap at $11.88 per review with a 10.47% failure rate, and ad_135's settled zero in outcome-report_2125 meets the condition for its caption test. | – |
| case_282 | PASS | The plan is correct: ad_34 projects 25 orders × $8.75 − $150 = $68.75, beating ad_33's $21.20, and both return rates are under 10%. | – |
| case_283 | PASS | The plan is right: ad_41 has the best cost at $6.92 per retained order and a 7.69% return rate, and the delivery_2143 click benchmark of 4.10% is correctly limited to clicks. | – |
| case_285 | PASS | The plan is right: delivery_2147 has only clicks on an ineligible placement, and ad_123 has the higher confirmed net value (7162.2) with returns at 4.55%, within 8%. | – |
| case_287 | PASS | The plan is right: ad_72 costs $5.52 per verified purchase against $7.53 for ad_71, has a 7.5% invalid-code rate, and delivery_2151 has no purchase report to benchmark against. | – |
| case_288 | PASS | The plan is correct: ad_28 costs $5.40 per qualifying household versus $6.66, with a 6.67% failure rate, and delivery_2155 counts only partial engaged sessions. | – |
| case_289 | PASS | The plan is right: ad_136 on Northeast desktop web has the lowest eligible cost per review ($3.11) with a 9.41% failure rate, and Northeast mobile has a $0 cap. | – |
| case_290 | PASS | The plan correctly funds ad_128 up to its $80 signed cap, leaves ad_127 at its $0 non-transferable cap, and leaves $80 unspent because no approved capacity remains. | – |
| case_291 | PASS | The plan is correct: ad_128 projects 36 orders and $88.40 net value, which beats ad_127's $49.30, and its 7.46% substitution rate is within the 10% limit. | – |
| case_293 | PASS | Booking both standalone options costs exactly $120 and yields 20 orders versus 17 for the bundle. Combined uninstalls are 4 of 40 installs (10%), meeting the limit, and spend stays within caps. | – |
| case_294 | PASS | The plan is right: it correctly credits the whole ad, since the caption line and button changed together. It funds eligible ad_152 ($3.84 vs $7.97, 8.66% failure) within the $145 cap. | – |
| case_295 | PASS | The plan correctly funds ad_01 on the only eligible placement, New York iOS mobile, at $3.71 per confirmed request with 9.24% rejection, and it explains the device breakdown. | – |
| case_296 | PASS | Correct: ad_124 earns $3709.92 net (192 × $25 − $1090.08), more than ad_123's $3229.92, and its 4.17% return rate is within the 8% limit. | – |
| case_297 | PASS | Funding ad_127 in Northeast iOS is correct: $6.28 per retained order and 8.21% substitution. Desktop's cheaper ad_128 has a $0 cap, though the plan misdescribes that cap. | – |
| case_298 | PASS | The plan funds ad_34, which has 13 confirmed retained orders (at least the 11 required) and an 8% return rate, up to its $75 cap; ad_33 stays pending until after the deadline. | – |
| case_299 | PASS | Both Northeast ads meet the 12% cap. ad_135 has 54 of 450 failures, exactly 12%, and costs $4.47 per qualifying review against $5.78, so it correctly earns the $125. | – |
| case_300 | PASS | The plan funds ad_107 at $4.35 per checkout, up to its $140 cap. It correctly rejects Square's 14-day all-interaction engagement count as a target, and its creative details match the images. | – |
| case_302 | PASS | The plan funds ad_117, which passes the limit at 9.32%, and correctly holds the edit because ad_181's return rate stays pending until 2026-07-21, after the deadline. | – |
| case_303 | PASS | The Mumbai note forbids stand-alone tiles, so single-image ad_34 cannot run. ad_33's gallery opens on the colour card, keeps the later dark-red in-hand frame and meets both limits. | – |
| case_304 | PASS | The plan is right: ad_124 is the only eligible ad showing QuietComfort Coastal Collection headphones, with $4.70 per outcome and a 4.84% return rate under the 8% limit. | – |
| case_305 | PASS | The note requires the written safety headline and bans the tilt visual. Only ad_213 has both the headline and an upright dresser, so $120 goes to ad_213 at $14.07 per confirmed request with 8.82% rejections. | – |
| case_306 | PASS | The plan is right: ad_63 has the lowest cost per open ($4.86) and a 2.56% rejection rate. It correctly rejects delivery_2172 as a benchmark because that extract reports only clicks. | – |
| case_307 | PASS | Only one full block may be booked; ad_42's $151 block projects 18 kept orders versus 13 for ad_41, and its 7.41% return rate is within the 10% limit. | – |
| case_308 | PASS | Only one complete block may be booked; ad_131's $112 block projects 12 verified publications against 8 for ad_132, and both meet the 10% failure ceiling. | – |
| case_309 | PASS | The plan is correct: ad_38 in California costs $7.40 per outcome with a 6% invalid rate, under the 8% cap. The cheaper ad_37 breaks the cap at 9%. | – |
| case_311 | PASS | The plan is correct: ad_132 has 10 confirmed outcomes (at least 8 required) and an 8.14% failure rate, and it is funded to its signed $60 cap; ad_131's result is pending until after the deadline. | – |
| case_312 | PASS | The plan correctly gives all $145 to ad_67, its approved cap, at $4.75 per fulfilled order versus $7.13 for ad_68, with cancellations at 5.56%, under 8%. | – |
| case_313 | PASS | The plan holds: ad_81 is capped at $95 by its signed note and ad_82 gets $65. ad_84 fails the 10% substitution limit at 14.95%, and the unrun test rightly leaves today's spend unchanged. | – |
| case_314 | PASS | The plan is right: ad_139 has the lowest confirmed cost ($4.53) with 10.53% failures under 12%, and delivery_2176 has no verified workflow report. | – |
| case_315 | PASS | The plan is sound: ad_117 has 20 confirmed retained orders (above the minimum of 9) at $4.26 each, a 7.14% return rate, and the $150 fits its placement cap. | – |
| case_316 | PASS | The plan is correct: ad_25 in Canada desktop ($2.57, 5% failed delivery) is the cheapest eligible placement with room, because US mobile ($2.34) has a $0 cap. | – |
| case_317 | PASS | The randomized test changed only the opening line, so credit is valid. ad_151 costs $4.40 versus $9.15, with an 8.73% failure rate that meets the limit, and gets the capped $145. | – |
| case_318 | PASS | In a randomized test, only the added opening line differed. The cost per outcome fell from $8.71 to $3.83 and the invalid rate of 6.90% met the 8% limit, so funding ad_154 is correct. | – |
| case_319 | PASS | The plan funds the two ads that meet the 8% invalid-estimate limit within their signed caps ($92 and $63). It excludes ad_154 at 13.4% and correctly keeps the unapproved test out of today's spend. | – |
| case_320 | PASS | The plan funds ad_117 and ad_118 at their signed caps; ad_121 is excluded for its 14.94% return rate. The creative description and the pending-test answer match the records. | – |
| case_322 | PASS | ad_102 in Los Angeles has the lowest cost per fulfilled order ($4.34), and its 70 of 875 cancellation rate is exactly 8%, so it meets the ≤8% cap. | – |
| case_323 | FAIL | ad_01 has a signed seven-day reconciliation of 23 (outcome-report_2197, reported 2026-01-26, before the cutoff), and the request says it replaces the earlier 13. That gives ad_01 about $4.86 per request, which beats ad_05's $6.58.; With the governing signed count of 23, ad_01 has the lower cost per eligible request, so the $120 should go to ad_01 in scope_490. | read_request, allocate |
| case_325 | PASS | The plan correctly rejects delivery_2180 as a benchmark because it has only engaged sessions and a partial final day. It funds ad_46, the cheapest eligible ad at $4.86 with 4.08% failures. | – |
| case_326 | PASS | The plan is right: ad_61 is the only eligible ad whose caption has both the scheduled-post preview wording and the checklist, and it meets the 12% limit at 8.2%. | – |
| case_327 | PASS | The plan is right: ad_86 has 13 confirmed outcomes at $6.33 with 8.22% failures and is capped at $60, while ad_85's outcomes stay pending until 2026-11-21. | – |
| case_328 | PASS | The plan is right: ad_121 breaks the 10% return limit at 14.94%, ad_117 is filled to its $90 cap and ad_118 receives $60, within its caps. | – |
| case_329 | PASS | The plan is right: ad_72 in Parbhani costs $2.80 per verified purchase against $4.00, has an 8% invalid code rate within the limit, and $150 fits its cap. | – |
| case_330 | PASS | The plan correctly attributes the 140 confirmed claims to ad_21, not ad_23. It funds both approved markets within their caps, and every funded ad stays within the 8% rejection limit. | – |
| case_331 | PASS | The plan is right: ad_85 has the lowest cost at $5.30 with 6.25% failures and fills the $120 cap. The Meesho click-rate and $9.97 per-order figures match delivery_2187. | – |
| case_332 | PASS | The newer $105 shared cap for ad_46 and ad_47 limits the split to $70 plus $35. Both ads meet the 8% failure limit, the metrics are correct, and the proposed caption test answers the client's question. | – |
| case_333 | PASS | The $135 shared cap for ad_72 and ad_71 binds, so after $85 to ad_72 at $5.21 per purchase only $50 remains for ad_71; all metrics and creative claims check out. | – |
| case_334 | PASS | The deck's 182 claims match ad_23's Greater London delivery. Both ad_23 placements meet the 8% rejected-claim limit and are funded to their caps, so the leftover $33 has no eligible room. | – |
| case_335 | PASS | The plan is correct: ad_33's signed note sets its cap to $0, so it gets nothing. ad_34 meets the 10% return limit and receives its full $75 cap. | – |
| case_336 | PASS | The plan is right: delivery_2191 counted engaged sessions over a partial window with no first-app-open report, and ad_63 has the lowest cost per open ($4.34) within the rejection limit. | – |
| case_337 | PASS | The randomized test changed only the opening line at equal spend, and ad_149's $3.37 versus $7.30 with 7.26% failures supports full funding and the credit. | – |
| case_339 | PASS | The plan is correct. Ad_50 in eligible scope_498 has the higher net value (8771.85 vs 6431.85) and a 5.34% late-delivery rate within the 8% limit, and $125 fills its cap. | – |
| case_340 | PASS | The plan funds ad_113 on Northeast mobile iOS at $5.94 per verified project with 6.45% failures; the cheaper desktop placement has a $0 cap and West Coast is ineligible. | – |
| case_342 | PASS | The plan is right: ad_101 on Los Angeles desktop web costs $6.62 per fulfilled order with 5.58% cancellation, and it is the best placement with room ($135 cap). | – |
| case_343 | PASS | Both reservations qualify on substitution rate, and ad_82 projects 29 orders for $89.40 net value against $57.30 for ad_81, so funding ad_82 with the full $160 is correct. | – |
| case_346 | PASS | The plan is correct: ad_93 projects 21 orders and $396.85 net value, beating ad_92's $289.40, and its 7% return rate is within the 10% ceiling. | – |
| case_347 | PASS | The plan funds ad_155 at its $155 cap ($3.17 per outcome, 6.80% invalid), credits the whole ad because caption and button changed together, and limits repetition to eligible California. | – |
| case_348 | PASS | The plan is correct: ad_33 has 22 confirmed retained orders at $6.16, clears the 11-outcome minimum and has a 7.41% return rate; ad_34 costs more and is capped. | – |
| case_349 | PASS | The plan is correct: ad_25 is the only eligible ad that passes the 80% audit (104 of 130), while ad_24 reaches 77.5%, so funding ad_25 up to its $140 cap is right. | – |
| case_350 | PASS | The plan is correct: ad_81 in scope_1249 has the lower cost per fulfilled order ($3.52) and meets the substitution limit, and delivery_2195 rightly has only clicks. | – |
| case_351 | PASS | The plan is correct: in scope_865, the only eligible placement, ad_38 costs $3.91 per outcome versus $12.39 for ad_37, and its 6.06% invalid rate meets the 8% limit. | – |
| case_352 | PASS | Allocations follow the caps and the 10% transfer limit, which excludes ad_29 in Dallas–Fort Worth at 13.11%. The $71 balance covers the $64 single-change test; only the timing answer is thin. | – |
| case_353 | PASS | The plan rightly gives the deck's 48 checkouts to ad_107 ($6.36 each) and fills the $70 US Eastern room and the $35 US Pacific room. Misrouting is 0% everywhere. | – |
| case_354 | PASS | Plan is right: delivery_2199 reports only clicks from an ineligible placement, and ad_54 costs $4.93 per attended demo with an 18.42% no-show rate. | – |
| case_355 | PASS | The test changes only the opening line, its batches can be pooled, and ad_187's $3.55 per outcome and 10.48% failure rate justify the full $130. | – |
| case_358 | PASS | Only ad_140 in the Northeast meets the 82% practice-org floor (76 of 90, 84.44%). The plan gives it the full $130 cap and correctly excludes ad_139 (78.16%) and the ineligible Warsaw placement. | – |
| case_359 | PASS | The plan correctly funds ad_117 to its $150 cap at $4.72 per retained order with an 8.33% return rate, and correctly rejects delivery_2203 because it counts all interactions over 14 days. | – |
| case_360 | PASS | Plan is right: ad_67 is cheaper ($2.52) but breaches the 8% cap at 9%, so ad_68 ($3.19, 6%) is the cheapest eligible ad within the limit. | – |
| case_361 | PASS | ad_85 in eligible Hyderabad has the lowest cost per qualifying order ($3.79 vs $5.37), and its 87/870 failure rate is exactly 10%, which meets the cap of at most 10%. | – |
| case_362 | PASS | The plan is right: of the two eligible California mobile iOS ads, ad_37 costs $5.70 per qualifying estimate against $12.22 for ad_38, and its 5.67% invalid rate meets the 8% limit. | – |
| case_364 | PASS | The plan is right: delivery_2207 reports only partial engaged sessions and no retained orders, and ad_123 leads on net value ($10023.72) within the 4.55% return limit and the $155 cap. | – |
| case_365 | PASS | The plan is correct: ad_127 has the lower cost per retained order ($4.79 vs $6.39) with 6.38% substitution, and the $160 fits its signed $160 cap. | – |
| case_366 | PASS | The plan is correct: ad_29 gets its $72 cap at $10.26 per outcome. ad_28's count stays pending until 2026-03-16, so the zero-count test condition is unmet. | – |
| case_367 | PASS | The plan is correct: ad_13's signed note caps it at $0, and ad_12 can take only its $65 approved cap while meeting the uninstall limit, so $65 rightly stays unspent. | – |
| case_370 | PASS | The plan is right: ad_41's signed note caps it at $0, so only ad_42 can take money, and the plan gives it its full $80 cap while meeting the return-rate limit. | – |
| case_371 | PASS | The plan funds ad_75 in eligible scope_1261 at $5.01 per attended test drive with a 14.29% no-show rate. That is the best eligible result within the 18% limit. | – |
| case_372 | PASS | In the only eligible placement, California desktop web, ad_118 costs $4.69 per retained order with a 6% return rate. That beats ad_117, so the capped $150 is correctly placed. | – |
| case_374 | PASS | The plan is correct: ad_33 Mumbai gets its $88 cap, ad_34 Delhi NCR gets $82, and ad_34 Mumbai is excluded for 12.73% returns. The $37 balance cannot cover the $56 test. | – |
| case_375 | PASS | The $130 shared cap effective 2026-02-03 limits ad_113 plus ad_114, so $82 plus $48 is correct and both metrics match the records; the test answers timing only loosely. | – |
| case_376 | PASS | The plan holds up: ad_205's played footage (21–25.8 s) shows the readable checkout and payment-method list the signed note requires, and it costs $7.87 against $10.65. | – |
| case_377 | PASS | The plan funds ad_13, the cheapest eligible ad at $4.42 per order with 6.52% uninstalls. It correctly rejects Dunkin's 14-day all-interaction count as an engagement benchmark. | – |
| case_378 | PASS | The randomized test changed only the opening line, and costs fell from $8.17 to $3.93 per order. Cancellations at 7.41% stay within 8%, so funding ad_175 is correct. | – |
| case_379 | PASS | The plan correctly funds ad_207: its 0 s frame shows the presenter at an open laptop, as the signed note requires. ad_206 opens at an empty table, and ad_207 has the lower cost per outcome. | – |
| case_380 | PASS | The plan is correct. Only ad_21 meets the 85% audited poster share, at 106 of 120 (88.33%), so all $135 goes to it; ad_23's 81.67% fails the limit. | – |
| case_382 | PASS | The plan correctly funds ad_107: it meets the 95% first-attempt floor (95 of 100) with zero live-mode misroutes, while the cheaper ad_108 fails the floor at 91%. | – |
| case_383 | FAIL | Both arms already state PIN-code delivery, so the test only moves the wording and cannot show whether stating PIN-code eligibility reduces mismatched clicks. The request asks for a comparison only if it addresses that question. | plan_test |
| case_384 | PASS | The plan funds ad_92 at $4.72 per retained order with 6.25% returns. It derives a comparable 3.02% click target from delivery_2225 and correctly says clicks cannot guide spend. | – |
| case_385 | PASS | The plan is correct: ad_97 has a signed $0 cap, so ad_98 receives its signed $65 cap at $7.98 per order with 6.45% uninstalls, and $65 stays unspent. | – |
| case_386 | PASS | The plan funds both ads to their signed caps ($80 + $60), which exactly fills the $140 shared cap; its cost and misrouting figures match the records. | – |
| case_387 | PASS | The plan holds: ad_81 on Atlanta mobile iOS costs $4.57 per fulfilled first order against $7.89 for ad_82, with 7.27% substitution, and it gets the full $160 cap. | – |
| case_388 | PASS | The plan is right: ad_216's served English caption is the only signed-off body copy, and it costs $5.47 per qualifying order with a 7.46% failure rate, so it gets the $120 cap. | – |
| case_389 | PASS | The plan correctly funds ad_54, whose audited share of 60 of 80 meets the 75% minimum; cheaper ad_55 fails at 72%, and $130 fills the cap. | – |
| case_390 | PASS | The plan is correct: ad_118 has 11 confirmed retained orders at $7.46, an 8% return rate and a signed $75 cap, while ad_117 stays pending until after the deadline. | – |
| case_391 | PASS | The signed note requires the shared meal table on screen. ad_221's played window shows it, while ad_220's woman-with-mug and gray-sweatshirt frames do not, so funding ad_221 is correct. | – |
| case_392 | PASS | The plan is right: the $125 shared cap effective 2026-02-17 limits ad_24 plus ad_25, so $80 to ad_24 and $45 to ad_25 is correct, and the metrics and creative details match the records. | – |
| case_393 | PASS | The plan is right: ad_144's test changed both its caption opening line and its button, so the gain is credited only to the complete ad. Its $3.57 cost and 10.89% rejection rate justify the $120. | – |
| case_394 | PASS | The plan is correct: ad_193 is the only cut whose played footage shows the required pickup-time selector (5–7 s), and it costs less ($15.62 vs $21.19) within the 10% uninstall limit. | – |
| case_395 | PASS | The plan is right: ad_86 in Hyderabad meets the 10% failure cap at 8% and $5.30 per order, while ad_85 fails at 11% and Pune is ineligible. | – |
| case_396 | PASS | Delivery records show the 133 downloads belong to ad_46 ($3.60 per download, 6.06% failed delivery), so funding it and ad_47 West to each cap is correct. | – |
| case_397 | PASS | The signed note requires a legible Salted Caramel Creme wrapper in the opening second; only ad_209 shows it at 0 s. Metrics, arms and the one-change follow-up test check out. | – |
| case_398 | PASS | The plan is right: ad_135 has the lowest confirmed cost per review ($4.06), meets the 12% failure limit, and takes the full $125 within its $125 cap. | – |
| case_399 | PASS | The plan is right: ad_182's return rate stays pending until 2026-06-24, after the 2026-06-23 deadline, so the budget goes to ad_123, whose 6.61% return rate meets the 8% limit. | – |
| case_400 | PASS | The plan is correct: ad_46 has the lower cost per confirmed download ($5.85 vs $8.78), meets the 8% failure limit, and its $120 cap absorbs the full budget. | – |
| case_401 | PASS | The plan funds ad_46 at its $70 cap and ad_47 at its $50 cap, totaling the current $120 shared cap; both meet the 8% limit, and the test addresses the question. | – |
| case_402 | PASS | The plan funds both eligible ads up to their signed caps, $52 and $83, and excludes ad_70 because its 13.04% cancellation rate breaks the 8% limit. | – |
| case_404 | PASS | The split is right: ad_67 gets its $87 signed cap and ad_68 gets the remaining $58, within its $83 cap. ad_70 fails the 8% cancellation limit at 13.04%. | – |
| case_406 | PASS | The plan is correct: ad_114 meets the 10% limit at $8.37 and is held to its $72 cap; ad_113 stays pending, so no follow-up test qualifies. | – |
| case_407 | PASS | Only ad_51 is eligible and shows Country Home play-focused creative; it gets the full $125 cap, meets the 4.92% late-delivery limit, and the creative claims match the frames. | – |
| case_408 | PASS | The plan correctly funds ad_114 in the Northeast: its 8% failure rate is within the 10% cap, while ad_113 fails at 11% and its West Coast placement is ineligible. | – |
| case_409 | PASS | The signed note admits only artwork with a tilted dresser and open drawers. ad_212 shows this and ad_213 shows an upright, closed dresser, so funding ad_212 is correct. | – |
| case_411 | PASS | The randomized test changed only the opening caption line, and orders doubled from 84 to 168 at the same 9.09% failure rate. The $120 goes to ad_171 in eligible Hyderabad. | – |
| case_412 | PASS | The plan holds up: the two disjoint, preassigned ad_146 blocks combine to $4.58 against $8.46 with 8.89% uninstalls, only the opening line differed, and $130 fits the cap. | – |
| case_413 | PASS | The plan correctly rejects delivery_2244, which counted engaged sessions with a partial final day. It funds ad_127 at its $160 cap with the lower $4.66 cost per retained order and 8.11% substitution. | – |
| case_414 | PASS | The plan is correct: ad_92 gets its $73 signed cap, and ad_93 in New York gets its $70 cap. ad_93 in California fails the return limit at 13.11%, and the $60 test exceeds the $41 left. | – |
| case_415 | PASS | The randomized test varied only the opening line. ad_166 cost $4.24 per fulfilled order against $6.96, with 6.60% cancellations under the 8% limit, so funding it is correct. | – |
| case_416 | PASS | The $125 shared cap for ad_107 and ad_108 limits ad_108 to $45 after ad_107's $80. Metrics, creative timings and the proposed single-change test match the records. | – |
| case_417 | PASS | The plan is right: ad_24 costs $4.00 per confirmed download against $5.25 for ad_25, and its 8% failed-delivery rate (20 of 250) meets the 8% cap. | – |
| case_418 | PASS | The plan is correct: ad_72 has 19 confirmed purchases at $3.78 with a 7.56% invalid-code rate, and its $150 cap holds the full budget. | – |
| case_419 | PASS | The plan is correct: ad_01 has the lowest confirmed cost per request in New York ($3.56), ad_05 passes the rejection limit in Chicago, and both placement caps are filled. | – |
| case_421 | PASS | ad_24 has 20 confirmed intended downloads at $5.38, above the 9-outcome minimum, with 5.83% failed delivery inside 8%, and fits its $140 cap. | – |
| case_422 | PASS | The plan is correct: ad_01 has 20 confirmed eligible requests at $4.18 each, clears the 9-outcome minimum, and its 9.52% rejection rate is within the 12% limit. | – |
| case_423 | PASS | The plan is right: ad_63 has a signed $0 cap, so the usable spend is ad_64's $70 cap, at $5.40 per open and a 1.92% rejection rate. | – |
| case_424 | PASS | The randomized test changed only the opening line at equal spend, so the credit is valid. ad_157 cost $5.04 against $10.47 at 7.07% failed delivery and is funded to its cap. | – |
| case_425 | PASS | The plan is correct: delivery_2248 only counts engaged sessions with a partial final day, and ad_97 in scope_1287 has the lowest cost per order ($5.66) with 8.51% uninstalls, so it gets all $130. | – |
| case_426 | PASS | The plan holds up: caps are respected ($58 note cap, $77 cap), ad_23 London fails 8%, and the test started 2026-12-11 returns 2026-12-14, after the review. | – |
| case_427 | PASS | The randomized test varied only the added opening line, so the credit is fair. ad_185 costs $2.72 against $5.90, with a 10.87% failure rate under 12%, and the West Coast placement is ineligible. | – |
| case_429 | PASS | Both US Eastern ads miss the 94% first-attempt floor (93/100 and 92/100), so the plan correctly withholds the $140 despite zero live-mode misroutes. | – |
| case_430 | PASS | The plan funds ad_67 in London, which has the best delivery-level cost of $4.80, and ad_68 in the West Midlands. It correctly treats the deck's 224-order credit to ad_68 as unconfirmed, and both funded ads pass the 8% cap. | – |
| case_431 | PASS | Only ad_24 in the US clears the 84% audited floor (108 of 126, 85.71%), so it correctly receives the full $140 cap; ad_25 fails at 78.69%. | – |
| case_432 | PASS | The plan holds: ad_23 gets its $67 approved ceiling at $8.13 per claim. No test is recommended because ad_21's count is pending until 2026-12-12, not a settled zero. | – |
| case_433 | PASS | The plan is correct: Accelerated needs one delivery day plus two review days and settles February 25. Standard settles February 26. $110 respects ad_24's cap at $5.29 and 5.56% failure. | – |
| case_434 | PASS | Among eligible desktop placements, ad_64 in scope_918 has the lowest cost per first app open at $5.68 versus $9.47, with a 2.63% rejection rate under 5%. The plan's figures match the records. | – |
| case_435 | PASS | The plan is sound. ad_220's played footage shows the solo kitchen-counter scene the signed handoff requires, its figures match the records ($6.04, 7.41%), and the proposed test changes one element. | – |
| case_436 | PASS | The plan funds ad_68 up to its signed $72 cap, which meets the 8% cancellation limit, and correctly leaves $73 unspent because ad_67's signed cap is $0. | – |
| case_437 | PASS | The plan is right: ad_127 is eligible and meets the 10% limit at 8.79%, and ad_183's substitution rate stays pending until 2026-05-13, after the deadline, so the edit waits. | – |
| case_438 | PASS | The plan credits the complete ad because the test changed both the caption and the button, and funds eligible ad_163 at $3.83 per outcome with a 10.81% failure rate. | – |
| case_440 | PASS | The request allows one complete block only. The $138 ad_29 block projects 19 households against 12 for ad_28, and its 7.46% failure rate passes the 10% limit. | – |
| case_441 | PASS | The plan funds ad_47 in both eligible markets up to their caps. Its confirmed costs are $3.62 and $7.30, and both failure rates are under 8%. It also correctly rejects the deck's unconfirmed credit to ad_46. | – |
| case_442 | PASS | The bundle's 17 orders at 6.67% uninstalls are the best valid choice, because Seattle's 3 uninstalls from 20 installs (15%) break the 12% cap and options cannot be prorated. | – |
| case_443 | PASS | The plan is right: ad_63 has the lower cost ($4.27 vs $5.98), meets the 5% rejection limit at 2.54%, and its $140 cap takes the full budget. | – |
| case_444 | PASS | The plan correctly gives the deck's 147 orders to ad_85 (delivery_1728), funds the cheapest qualifying ad in each market to its cap, and both failure rates are below 10%. | – |
| case_446 | PASS | The plan funds ad_102 in LA at its $51 cap and ad_101 in OC at $71; ad_101 LA fails cancellation (10.71%). The $54 balance covers $27 per arm. | – |
| case_447 | PASS | The plan is correct: ad_05 is the cheapest at $3.09 per confirmed request in scope_930, the only eligible placement, with a 10.47% rejection rate under 12% and $120 filling the cap. | – |
| case_448 | PASS | delivery_2255 has only clicks from an ineligible placement, so it is no benchmark; ad_97 has the lowest cost ($5.88) and an 8.51% uninstall rate under the limit. | – |
| case_449 | PASS | The plan holds up: ad_173 costs $5.32 per kept order against $9.83, with returns of 9.17%, inside the 10% limit, and only the caption line differed between arms. | – |
| case_450 | PASS | The plan correctly funds ad_128 on Northeast desktop web, the lowest cost per retained order ($4.99) with 8.33% substitution under 10%, and correctly identifies device as the breakdown that matters. | – |
| case_451 | PASS | ad_51 ties on net value, but it lacks Cozy Cottage unboxing and gift-focused caption copy, while ad_50 shows the boxed Cozy Cottage and gift copy, so funding ad_50 is correct. | – |
| case_452 | PASS | Only ad_72 has Parbhani participating parlour wording and a Parbhani storefront, as its caption and image show. Its $5.09 cost and 8% invalid rate meet the limits. | – |
| case_453 | PASS | The plan funds ad_98, the only eligible ad within the cap at 8% uninstalls and $5.10 per order; ad_97 breaks the cap at 11%, and Texas is ineligible. | – |
| case_454 | PASS | The plan correctly funds ad_215: its render visibly shows the cleared light silver finish, it costs $7.04 versus $9.51 per estimate, and its 5.97% invalid rate is within 8%. | – |
| case_455 | PASS | The signed handoff requires Telugu body copy in Hyderabad, so only ad_217 qualifies. Its $120 funding and its metrics, comparison and one-change test agree with the records. | – |
| case_456 | PASS | ad_195's 0–5.2 s footage never shows a Fold8 screen labeled Quick Share, while ad_194 shows one at about 9.8–10.8 s, so funding ad_194 follows the signed note. | – |
| case_457 | PASS | The test was fair and its batches add to 81 purchases for $352.23 ($4.35) against $7.34, with 8.41% invalid codes. The plan honours the signed top-76% crop that removes the other store's address. | – |
| case_458 | PASS | The randomized test changed only the opening line. ad_159 earned $3,457.72 net versus $1,819.72, with 7.08% late delivery under the 8% limit, so $125 to ad_159 is correct. | – |
| case_459 | PASS | Allocation and answer are correct: the accelerated slot has only 13 of 16 needed users, and the standard slot's results arrive February 26, after the February 25 readout. | – |
| case_460 | PASS | The plan is sound: ad_123 on New York mobile iOS has the highest net value ($10,758.02) among placements with room, and its 5.77% return rate is within the 8% limit. | – |
| case_461 | PASS | The plan is correct: ad_97 in Colorado has the lowest cost per fulfilled first order ($3.69) and its 10.0% uninstall rate meets the ≤10% cap. Texas is ineligible. | – |
| case_462 | PASS | The plan is correct. ad_09's signed capacity is $0, so the full $62 cap goes to ad_11, whose late fulfillment rate of 2.53% meets the 6% limit; $63 correctly stays unspent. | – |
| case_463 | PASS | The plan funds ad_92 in California at its $62 cap ($3.31 per retained order, 6.67% returns) and ad_93 in New York at its $35 cap, and correctly rejects the deck's unconfirmed credit. | – |
| case_464 | PASS | In the only eligible placement, Twin Cities desktop web, ad_11 cost $4.22 per net fulfilled unit against ad_09's $9.71, with a 3.33% late rate under the 6% limit. | – |
| case_465 | PASS | The plan funds ad_37 and ad_38 up to their signed caps of $57 and $88, excludes ad_154 for 13.4% invalid estimates, and proposes a fair single-change test. | – |
| case_466 | PASS | The plan correctly funds ad_11. Its late rate is 4% (30 of 750), within the 6% cap, while ad_09's 7% breaks the cap and Chicago is ineligible. | – |
| case_467 | PASS | The plan is right: ad_13 has the lowest cost per fulfilled order ($6.32), a 7.41% uninstall rate within the limit, and receives its full $130 signed cap. | – |
| case_468 | PASS | The plan is right: ad_123 has the higher net value per dollar ($12.21 vs $8.77) and meets the 8% return limit, and its $155 cap absorbs the full budget. | – |
| case_469 | PASS | Plan is right: ad_37 in scope_1309 has the lowest confirmed cost ($5.31) with a 5.41% invalid rate, and delivery_2278 only reports clicks, so it is no benchmark. | – |
| case_470 | PASS | Projections are correct: ad_101 gets 19 orders at $5.25, net -$35.25, and ad_102 gets 14 orders at $6.50, net -$44. With both negative, leaving $135 unallocated follows the request. | – |
| case_471 | PASS | The randomized Mumbai test varied only the opening caption line. ad_153 cost $5.33 per retained order against $8.76, with a 9.2% return rate under the 10% limit, so funding it is correct. | – |
| case_472 | PASS | The plan funds ad_51 to its caps in both approved markets and correctly assigns the deck's 184 kept orders to ad_51 Northeast. All figures match the records. | – |
| case_473 | PASS | The plan is correct: ad_37 has a signed $0 cap, so the only usable spend is ad_38's $77, at $14.10 per estimate and 5.26% invalid estimates, within the 8% limit. | – |
| case_474 | PASS | The randomized test changed only the opening line. ad_182 earned $6,749.68 net with a 7.53% return rate under the 8% limit, so the full $155 to it is correct. | – |
| case_477 | PASS | Only one complete block may be booked; ad_12's $116 block projects 18 orders versus 12 for ad_13's $57 block, and its 7.14% uninstall rate is within 10%. | – |
| case_479 | PASS | The randomized test changed only the opening caption line. ad_181 cost $5.87 per retained order against $10.28, with an 8.74% return rate under the 10% limit, so the yes answer holds. | – |
| case_480 | PASS | ad_58 has the lower confirmed cost per cross-post ($5.17 vs $7.55) and an 8.75% failure rate within 12%, so it correctly gets the full $135 its signed cap allows. | – |
| case_481 | PASS | Correct: ad_107 in eligible US Eastern costs $3.73 per first completed test checkout versus $5.06 for ad_108, and its 7 of 350 misrouting equals the 2% cap. | – |
| case_482 | PASS | The plan funds ad_101 at its $67 signed cap. ad_102's settled count is zero (outcome-report_2484), so the note's condition for proposing a single-change follow-up test is met. | – |
| case_483 | PASS | The plan is right: delivery_2282 has clicks only and no fulfilled-order report, so it is no usable benchmark, and ad_67 has the best eligible cost ($5.55) within the cancellation limit. | – |
| case_484 | PASS | The plan is right. Among eligible mobile placements, ad_63 costs $5.21 per eligible first app open against $7.38 for ad_64, with a 2.67% rejection rate under the 5% limit, and gets the full $140 cap. | – |
| case_485 | PASS | The plan is right: ad_46 in scope_1315 has the lowest cost per confirmed download ($4.80) with a 4.08% failure rate, and delivery_2286 has no outcome report. | – |
| case_486 | PASS | The plan funds ad_165 at $3.25 per first app open with 4.35% rejection, credits the full ad because caption and button changed together, and correctly excludes ineligible area B. | – |
| case_487 | PASS | The plan is correct: ad_05 has 11 confirmed outcomes at $8.12 each with a 9.88% rejection rate, and it is capped at $60. ad_01's results are pending until after the deadline. | – |
| case_488 | PASS | The plan is right: ad_75 has the lower cost per attended test drive ($3.23 against $4.44), a no-show rate under 18%, and a $155 cap that covers the full budget. | – |
| case_490 | PASS | The plan is correct: ad_75 is capped at $85 by its signed note, and ad_76 West Midlands gets its $78 cap. ad_76 London fails the 18% no-show limit, and the $41 left is $15 short of the $56 test. | – |
| case_491 | PASS | In Texas desktop web, the only eligible placement, ad_132 costs $3.56 per verified first publish versus $7.13 for ad_131. Its 7.14% failure rate is within the 10% limit. | – |
| case_492 | PASS | The plan is correct: ad_123's signed note sets its cap at $0, so ad_124 receives its approved $77 cap and meets the 8% return limit at 4.35%. | – |
| case_494 | PASS | The plan funds ad_09, the best eligible ad: 320 net units at $3.74 each and 2.70% late fulfillment. It rightly rejects delivery_2290 as an engagement benchmark, since it counts all interactions over 14 days. | – |
| case_495 | PASS | The plan uses all $120 within the $120 shared cap and the signed $70 and $50 ad caps, its metrics match the records, and its proposed test varies only message order. | – |
| case_497 | PASS | The plan correctly funds eligible ad_113 in scope_581, which has the lower cost ($4.48 vs $6.08) and a 10.0% verification failure rate that meets the ≤10% cap. | – |
| case_498 | PASS | The plan is right: ad_68 has 13 confirmed fulfilled orders at $8.60, a 5.41% cancellation rate and a $72 signed cap, and ad_67's outcome is pending past the deadline. | – |
| case_499 | PASS | ad_41 has the lowest cost per retained order ($4.44) and a 7.94% return rate under the 10% limit, and its $160 cap absorbs the full $160 budget. | – |
| case_500 | PASS | The plan fills the $130 shared cap within the ad caps of $75 and $55. Both ads pass the 12% limit, and the proposed cue test changes one element and is judged on verified workflows. | – |
| case_501 | PASS | The randomized test changed only the opening caption line. ad_164 cost $3.19 against $6.63 with rejections within 5%. All $140 correctly goes to eligible area A, and area B is ineligible. | – |
| case_502 | PASS | The plan is correct: delivery_2294 counts engaged sessions with a partial final day and no confirmed requests, and ad_01 costs $5.34 per request with 9.09% rejections. | – |
| case_503 | PASS | The plan holds: ad_186 costs $3.12 against $6.76 with an 11.46% failure rate under 12%, and it credits the whole ad because both the caption and the button changed. | – |
| case_505 | PASS | The plan is correct: the deck's 162 matches ad_117's delivery record, not ad_118's. ad_117 is cheapest at $3.62 with 7.59% returns, and both placement caps are respected. | – |
| case_507 | PASS | The plan is correct: ad_37 in California costs $5.47 per qualifying estimate against $7.42 for ad_38, and its 88/1100 = 8.0% invalid rate meets the ≤8% cap. | – |
| case_510 | PASS | ad_131 in Texas is cheaper but fails the 10% cap at 11%. ad_132 meets it at 8% (20 of 250), so its $120 at the placement cap is correct. | – |
| case_512 | PASS | Confirmed outcome reports give ad_11 238 units in Twin Cities against ad_09's 154, so ad_11 rightly fills both capped markets with late rates under 6%. | – |
| case_513 | PASS | Holding the $135 is right: ad_102 shows single-serve Da Hong Pao oolong artwork, which the note excludes. The matching ad_101 card fails the cancellation limit at 31 of 348 (8.91%). | – |
| case_514 | PASS | The plan is correct. ad_92's signed cap is $0, so the usable extra spend is ad_93's $62 cap, and ad_93's 7.64% return rate meets the 10% limit. | – |
| case_515 | PASS | The allocation is correct: $85 to the cheaper ad_72 ($5.11) and $65 to ad_71 fill both signed caps and the $150 shared cap, and both meet the 10% invalid limit. | – |
| case_516 | PASS | The plan correctly funds ad_11, the only eligible AirPods Max 2 ad (170 net units, 2.94% late rate), describes its creative accurately and answers the pickup question. | – |
| case_517 | PASS | The plan correctly rejects delivery_2304, which counts only engaged sessions with a partial final day, and funds ad_33 at $3.66 per retained order with 6.06% returns. | – |
| case_518 | PASS | Both ads pass the 10% ceiling. ad_127's 31 projected orders at $7.45 net give $70.95, beating ad_128's $50.60, so the full $160 to ad_127 is correct. | – |
| case_519 | PASS | The plan funds ad_24 in scope_984 at its $140 cap, the cheapest eligible placement at $2.73 per confirmed intended download, with a 6.35% failed delivery rate under the 8% limit. | – |
| case_520 | PASS | Only one complete block is allowed; ad_13's $123 block projects 13 orders (123/811.3×91) versus 8 for ad_12, with a 7.89% uninstall rate under 10%. | – |
| case_521 | PASS | The plan is right: ad_75 has the lowest cost per attended test drive ($4.40 against $5.70) and its 18% no-show rate (90 of 500) meets the 18% cap. | – |
| case_522 | PASS | The plan is correct: ad_93 has 10 confirmed retained orders at $8.20 and a 7.69% return rate, it is funded at its $62 cap, and ad_92 stays pending until 2026-09-27. | – |
| case_523 | PASS | The $105 shared cap effective 2026-11-16 limits ad_85 and ad_86 combined, so $70 plus $35 is correct; the metrics, creative details and proposed test match the records. | – |
| case_525 | PASS | The plan funds ad_108 at its signed $70 cap ($5.27 per checkout, 0% misrouting) and correctly holds the ad_107 test because the signed count is pending until 2026-10-25. | – |
| case_526 | PASS | The delivery reports put the deck's 154 orders on ad_97 ($5.87 per order, 5.88% uninstalls). Both funded placements meet the uninstall limit, and the $65 and $35 caps are filled correctly. | – |
| case_528 | PASS | In a randomized test where only the caption differed, ad_174 cost $3.31 per fulfilled order versus $5.80, with 8.85% uninstalls. Funding it to its $130 cap is correct. | – |
| case_529 | PASS | The plan correctly sets aside the deck's planning credit, funds ad_93, the lowest-cost confirmed ad, and fills both market caps ($62, $35); all return rates are under 10%. | – |
| case_531 | PASS | The randomized test changed only the opening caption line, so the plan can credit it. Cost per outcome fell from $8.21 to $4.11, misrouting stayed under 2%, and funding stays in eligible US Eastern. | – |
| case_532 | PASS | The plan is correct: at the signed rates, ad_11 returns $3538.44 net against $3058.44 for ad_09, and its 3.85% late rate stays within the 6% limit. | – |
| case_533 | PASS | The plan funds ad_41 and ad_42 to their signed caps of $60 and $90. It excludes ad_45 because its 15% return rate breaks the 10% limit, and the workflow-timing test is accurate. | – |
| case_534 | PASS | The plan is right. Ad_131 costs $7.54 per verified publish against $9.70 and has an 8.33% failure rate. It is funded to its $120 cap, and delivery_2308 is correctly rejected because it has no publish report. | – |
| case_535 | PASS | The plan is right: ad_63 has 21 confirmed outcomes at $4.72 each, a 2.31% rejection rate, and a $140 cap, so it beats ad_64 at $8.26. | – |
| case_536 | PASS | The signed note requires the readable purple Payment Links title card, which ad_204 shows; ad_205 shows only a checkout capture, so funding ad_204 is correct. | – |
| case_537 | PASS | The delivery reports credit 65 attended demos to ad_55 in the Northeast, not ad_54. Both ad_55 placements meet the 20% no-show limit and are funded to their caps. | – |
| case_538 | PASS | The plan is correct: ad_23 on desktop web has the lowest eligible cost per confirmed claim, $3.18, with a 3.51% rejection rate, and the full $135 fits its cap. | – |
| case_539 | PASS | In a randomized test, the opening caption line was the only change. Cost per confirmed request fell from $7.95 to $3.67 and rejections stayed under 12%, so funding ad_143 is correct. | – |
| case_541 | PASS | The plan funds eligible ad_139 at its $130 cap ($6.55 per outcome, 10.87% failure). It correctly calls the test inconclusive because of the unlinked retry roster and proposes a clean redesign. | – |
| case_542 | PASS | In eligible US Eastern, ad_107 is cheaper but misroutes 3% (9 of 300), above the 2% cap, so ad_108 (0 of 405) correctly gets the $140. | – |
| case_543 | PASS | The plan funds ad_85 on Hyderabad iOS, the only eligible placement. Its cost is $5.01 against $8.65 for ad_86, and its 7.38% failure rate is within the 10% limit. | – |
| case_544 | PASS | The plan holds: ad_117 has the lowest cost per retained order ($4.69), meets the 10% return limit at 7.41%, and $150 fills its signed cap. | – |
| case_545 | PASS | The plan funds ad_98 up to its signed $65 cap. It has 11 confirmed orders (at least 9) and a 7.95% uninstall rate. ad_97's outcomes stay pending until after the deadline. | – |
| case_546 | PASS | Confirmed reports show ad_29 at $4.12 in Dallas–Fort Worth and $7.42 in Houston, both under the 10% failure limit. The plan funds both placement caps ($107) and correctly rejects the deck's 88 for ad_28. | – |
| case_547 | PASS | The plan holds: ad_124 on New York desktop web has the best eligible net value ($8062.72, 5% returns), iOS placements are capped at $0, and Massachusetts is ineligible. | – |
| case_548 | PASS | The plan funds eligible ad_113 at $3.55 per verified outcome against $5.32, with a 7.29% failure rate inside the 10% limit, and it explains the starter-project gap. | – |
| case_550 | PASS | The randomized test changed only the opening line. ad_145 delivered 154 net units at $5.61 each with 5.36% late fulfillment, so funding it to the $125 cap is correct. | – |
| case_551 | PASS | ad_135 is cheaper at $4.66, but its 13% failure rate breaks the 12% cap. ad_136 meets it at 10%, so the full $125, its placement cap, correctly goes to ad_136. | – |
| case_552 | FAIL | The deck's 210 is ad_64's two delivery records added together (126 in area A plus 84 in area B), not ad_63's 210. The match with ad_63's figure is a coincidence. The real flaw is pooling two markets, not crediting the wrong creative. The allocation is unaffected, because ad_63 still has the lowest cost per open in area A. | get_comparison |
| case_553 | PASS | In the eligible Northeast placement, ad_139 costs $4.60 per verified workflow against $6.03 for ad_140 and sits at the 12% failure cap (45 of 375), so it rightly gets the $130. | – |
| case_554 | PASS | The plan funds eligible ad_114, which has the lower cost per verified project ($4.79 vs $7.18) and a 7% failure rate within the 10% limit. Its conversion figures match the records. | – |
| case_555 | PASS | The plan is correct: ad_64 has 12 confirmed opens at $9.24 and is held to its $70 signed cap, while ad_63's outcomes stay pending until after the deadline. | – |
| case_556 | PASS | The plan rightly credits the deck's 88 outcomes to ad_28, not ad_29. It fills the $72 Dallas–Fort Worth and $35 Houston caps with ads under the 10% transfer-failure limit. | – |
| case_557 | PASS | The plan is correct: ad_50's signed note caps it at $0, so $62 goes to ad_51 at its $62 cap, which meets the 8% late-delivery limit, and $63 stays unspent. | – |
| case_559 | PASS | The plan is correct: ad_51 has 13 confirmed retained orders, above the 11 required, a 5.68% late rate and a $62 signed cap, while ad_50's outcome is still pending. | – |
| case_561 | PASS | The plan correctly funds only ad_67 ($6.54, 7.29% cancellation), and it holds the caption edit because ad_166's cancellation rate stays pending until 2026-12-23, after the 2026-12-22 deadline. | – |
| case_562 | PASS | The plan is correct: ad_54 costs $4.27 per attended qualified demo against $5.80 for ad_55, and its 78-of-390 no-show rate meets the 20% cap. | – |
| case_565 | PASS | The plan is sound. The pooled ad_184 batches come from disjoint subjects on one roster and give 110 outcomes at $5.60 with 8.77% failures, within the 10% limit. | – |
| case_567 | PASS | The plan is correct: ad_37 has the lower cost per outcome ($8.33 vs $14.57), meets the 8% invalid-estimate limit, and receives its full $155 approved cap. | – |
| case_568 | PASS | The plan is right: ad_09 has 21 confirmed net units at $4.53 each and a 2.96% late rate, and $125 fits its placement cap. | – |
| case_569 | PASS | The plan is right: ad_51 earns more net value ($4,278.95, from 208 kept orders at $25, versus $3,758.95) and its 4.84% late delivery rate meets the 8% limit. | – |
| case_570 | PASS | The plan funds text-only ad_12, which meets the signed caption-only note. Its $7.04 cost per order and 6.52% uninstall rate check out, and the wording idea matches ad_13's frames. | – |
| case_571 | PASS | The signed report_2674 settles ad_21 at zero confirmed claims, so the account note's condition for a follow-up test is met. ad_23 at $8.80 and 6.06% gets its $67 cap. | – |
| case_572 | PASS | Only ad_131's caption has first sandbox publish walkthrough copy, which placement approval requires. ad_132 ties on $8.48 per outcome but has benefit-only copy, so funding ad_131 is correct. | – |
| case_573 | PASS | The plan correctly rejects delivery_2321, which has only clicks and no verified projects. It funds eligible ad_113 at $4.26 per verified project with a 7.32% failure rate, within its cap. | – |
| case_574 | PASS | The plan is correct: ad_33 has the lower cost per retained order ($4.55 vs $7.03) and a 5.71% return rate within the 10% limit, and its $150 cap absorbs the whole budget. | – |
| case_575 | PASS | The plan rejects the deck's unverified credit and funds ad_34 at each cap; it has the lowest confirmed cost ($3.26) and stays under the 10% return limit. | – |
| case_576 | PASS | The plan is correct. ad_58 has a signed $0 cap, so ad_61's $67 cap is the only usable capacity, and its 9.21% failure rate is within the 12% limit. | – |
| case_577 | PASS | The plan is correct: ad_50 in the Northeast breaks the 8% cap (81 of 900 = 9%), so the $125 goes to eligible ad_51 at 6% (72 of 1200). | – |
| case_578 | FAIL | The video's speech captions show “...THAN ... TO BE.” at the claimed time, then the logo. Nothing shows the line “Check out Stripe today,” so the test arm and the creative recommendation rest on a closing line that does not exist. | inspect_creative |
| case_579 | PASS | The plan funds ad_210, the only ad whose cover shows the edition name the signed note requires. Its $6.07 cost and 5.88% failure rate match the records, and its test changes one element. | – |
| case_580 | PASS | The plan is correct: ad_81 is cheaper but breaks the 10% cap at 11% (121 of 1100), so ad_82 at 8% earns its $160 placement cap. | – |
| case_581 | FAIL | ad_68 uses the same festive get-together multipack video in a different crop, so it also meets the video condition. ad_67 still wins because its cancellation rate is lower (5% vs 6%) at the same cost.; The rule is about the video, and ad_68's video is festive. Only its caption is about the weekend, so saying it fails the rule misstates the records. | inspect_creative |
| case_582 | PASS | The plan funds ad_72 at $5.63 per verified purchase with a 7.5% invalid-code rate, and correctly rejects delivery_2331 because it has clicks but no purchase report. | – |
| case_584 | PASS | The plan correctly credits the deck's 154 retained orders to ad_42 in California at $6.16. It funds ad_42 to its caps in both markets, and both return rates are under 10%. | – |
| case_585 | PASS | The plan correctly funds ad_118 in both placements: delivery reports put the deck's 234 retained orders on ad_118 in California, and all return rates are under 10%. | – |
| case_586 | PASS | The request allows only one complete block; ad_75's $139 block projects 29 attended drives versus 19 for ad_76, and both no-show rates stay under 18%. | – |
| case_587 | PASS | The plan correctly funds ad_58 in scope_1351 ($3.77 per cross-post, 10.42% failure rate within the limit) and correctly rejects delivery_2335, which has no outcome reports and different dates. | – |
| case_588 | PASS | The signed note reserves the California placement for the all-black shoe, so funding ad_218 rather than the cheaper white ad_219 is correct, and the metrics check out. | – |
| case_589 | PASS | The plan puts the full $125 into ad_50, the eligible ad with higher net value (7505.12), within its $125 cap and a 5.19% late-delivery rate under the 8% limit. | – |
| case_590 | PASS | In eligible Texas, ad_131 has the lowest cost per verified publish ($4.96 versus $6.62), and its 21 of 210 failure rate (10%) meets the 10% cap, so it earns the $120. | – |
| case_591 | PASS | The plan is right: the confirmed reports give ad_124 176 retained orders in New York against 110 for ad_123, and all funded placements stay under the 8% return limit. | – |
| case_592 | PASS | The plan funds ad_75 at its $69 signed cap and ad_76 West Midlands at $78, and excludes ad_76 London for its 20.69% no-show rate. The $57 left covers a $56 single-change test. | – |
| case_593 | PASS | Only Northeast iOS is eligible. There, ad_139 costs $3.76 per verified first workflow against $5.91 for ad_140, with a 10.22% failure rate, so $130 to the cap is right. | – |
| case_595 | PASS | Only ad_71 is eligible and carries the required Panchvati, Nashik wording and storefront image, at $5.20 per purchase with a 7.69% invalid code rate under the 10% limit. | – |
| case_596 | PASS | The plan funds ad_41 in eligible California at $7.28 per retained order with an 8.70% return rate. It correctly excludes the $1.82 open-audience refill and specifies a clean household-level rerun. | – |
| case_597 | PASS | The plan is right: ad_11 has 12 confirmed net units (meets the 10-outcome rule) and is held to its signed $62 cap, while ad_09 stays pending until 2026-12-20. | – |
| case_598 | PASS | The plan funds ad_33 at its $60 signed cap and ad_34 Delhi at its $82 cap, excludes ad_34 Mumbai (12.73% returns), and the $56 test fits the $65 balance. | – |
| case_599 | PASS | Only ad_58 is eligible and meets the calendar-first, no-checklist rule, at $5.54 per outcome and 9.68% failure. ad_61 opens on the preview and includes a checklist. | – |
| case_600 | PASS | The plan is right: ad_164 fails the 5% rejection limit at 9.57%, and the signed caps of $50 and $80 hold, leaving $10 unspent; the proposed caption test is sound. | – |
| case_601 | PASS | The plan is correct: ad_13 is eligible and cheapest at $4.58 with 6.52% uninstalls, and its Dunkin' click-rate (3.52% vs 1.64%) and creative details match the records. | – |
| case_602 | PASS | In the only eligible scope (Texas mobile iOS), ad_131 costs $3.49 per verified publish versus $5.49 and stays under the 10% failure limit. The plan correctly excludes the ineligible desktop results. | – |
| case_603 | PASS | In the only eligible placement, Greater London iOS mobile, ad_67 costs $5.06 per fulfilled order versus $9.56 with 5.35% cancellations, so $145 at the cap is correct. | – |
| case_604 | PASS | The plan is right: ad_71 in Nashik costs $3.93 per verified purchase against $5.51 for ad_72, has 6.67% invalid codes, and has no placement cap. | – |
| case_605 | PASS | The delivery reports give ad_68, not ad_67, the 224 fulfilled orders, at $4.73 each. Both funded placements are under the 8% cancellation limit and filled to their caps. | – |
| case_606 | PASS | The plan correctly rejects delivery_2352 as a benchmark because it has only clicks, and it funds ad_50, which has the higher confirmed net value (3359.5) and a late-delivery rate within the limit. | – |
| case_607 | PASS | The plan correctly rejects delivery_2356 as a benchmark because it reports only engaged sessions and has a partial last day. It funds ad_37, which has the lower cost per estimate ($5.47) and an invalid rate within the limit. | – |
| case_608 | PASS | The plan is right: ad_29 on desktop in Dallas–Fort Worth costs $4.94 per qualified household with a 7.47% failure rate, and it is the best placement with room. | – |
| case_609 | PASS | The plan is right. ad_140 has 12 confirmed outcomes at $8.84 and a 9.82% failure rate, and its signed cap is $65. ad_139 is pending until 2026-11-15, so the other $65 rightly stays unspent. | – |
| case_610 | PASS | Only ad_123 is a still of Coastal Collection open-ear earbuds; ad_124 is a headphone video. ad_123's figures match the records: $4.63 per order and a 5% return rate. | – |
| case_611 | PASS | Only scope_1058 is eligible with room ($125 cap), and ad_135 there costs $3.71 per confirmed review versus $6.19, with a 10.34% failure rate under 12%. | – |
| case_612 | PASS | The $145 goes to ad_197, the cheaper ad at $23.07 versus $31.57. It shows the price and the four-line qualifier legibly from 8.2 s and has a 6.45% transfer failure rate. | – |
| case_613 | PASS | In a randomized, equal-spend test, ad_180 delivered $4.48 per verified project against $10.17, with 9.38% failures under the 10% limit; credit correctly goes to the whole ad. | – |
| case_614 | PASS | The signed sign-off requires the physical sign and the presenter's purple board. Only ad_21 shows both; ad_23 is animated only, so $116 to ad_21 is correct. | – |
| case_617 | PASS | The plan gives all $125 to ad_92, which fits its $125 cap, has the lowest cost per retained order ($3.96) and a 7.41% return rate under 10%. | – |
| case_618 | PASS | The split respects the $95 and $90 signed caps and excludes ad_45 for its 15% return rate. The Quick Share timing test changes one element and correctly leaves today's spend unchanged. | – |
| case_619 | PASS | The plan is correct: ad_82 has 12 confirmed orders at $8.91 and a 7.53% substitution rate, capped at $80 by signed note; ad_81's results stay pending until after the deadline. | – |
| case_620 | PASS | Delivery records show ad_64 at $5.84 per open in area A versus ad_63 at $9.73. Both ad_64 placements meet the 5% rejection limit and are funded to their caps. | – |
| case_621 | PASS | The plan is right: ad_85 has 22 confirmed qualifying orders, above the minimum of 11, the lowest cost at $4.46, a 7.08% failure rate, and room under its $120 cap. | – |
| case_622 | PASS | The plan correctly gives the full $130 to ad_97, which has the lower cost per fulfilled first order ($5.21 vs $7.30), meets the uninstall limit, and fits its $130 cap. | – |
| case_624 | PASS | In the only eligible placement, California iOS mobile, ad_117 is cheapest ($5.88 vs $12.61 per retained order) with a 7.62% return rate, and the $150 fills its cap. | – |
| case_625 | PASS | ad_75 uses Learn More, its artwork reads only “RENAULT KANGOO VAN” and it lacks a dealer invitation. ad_76 meets all signed conditions and receives its $128 cap. | – |
| case_626 | PASS | Using the in-force 96 orders, ad_81 projects 26 orders and $109.10 net, beating ad_82's 34 orders and $27. Its substitution rate is 8%, within the 10% limit. | – |
| case_627 | PASS | The plan is right. ad_203's played footage shows the required 'Release notes draft' with its Highlights section (Image 3), and it costs $6.55 against $8.92. ad_202 never shows Highlights. | – |
| case_628 | PASS | The plan passes. It gives ad_81 its $60 signed cap and ad_82 its $90 cap, both under 10% substitution, and correctly excludes ad_84 at 14.95%; the caption test addresses the question. | – |
| case_629 | PASS | The plan is correct: ad_75's signed note leaves $0 capacity, ad_76 meets the 15.07% no-show limit within its $77 cap, and the remaining $78 has nowhere to go. | – |
| case_631 | PASS | The plan funds the two ads that meet the 10% uninstall limit within their signed caps ($80 and $75). It rightly excludes ad_99, whose uninstall rate is 15%, and answers both questions. | – |
| case_632 | PASS | The randomized test changed only the opening caption line, so it can take the credit; ad_168 costs $4.44 versus $9.61 with a 17.14% no-show rate, under 18%. | – |
| case_634 | PASS | The plan holds up. ad_37 has 19 confirmed outcomes at $4.97 each, has no cap and has a 6.19% invalid rate under the 8% limit, so funding it with all $155 is correct. | – |
| case_635 | PASS | The plan is right: ad_139 has 21 confirmed outcomes at $5.09, a 10.53% failure rate under the 12% limit, and its $130 cap fits the full budget. | – |
| case_638 | PASS | The signed top-76% crop hides the Sambhajinagar address. ad_188 wins at $4.28 per purchase against $7.23, with an 8.41% invalid-code rate. The randomized test changed only caption language. | – |
| case_639 | PASS | Both Nashik ads use a full storefront image showing a Sambhajinagar address, and no crop or alternate is allowed, so holding all $150 is correct. | – |
| case_640 | PASS | The plan is right: the randomized test changed only the copy language, and Telugu ad_189 cost $3.61 versus $7.21 per order, with both at a 9.09% failure rate. | – |
| case_641 | PASS | The plan is correct: ad_190 is eligible, costs $3.23 versus $6.46 with an 8.85% failure rate, and the plan does not credit the translation alone because the button also changed. | – |
| case_642 | PASS | The audit has 0 misroutes in 98 checkouts and at most 2 from the unresolved ones, so ad_191's worst case is 2/100 = 2%. That meets the limit, so funding the cheaper ad_191 is right. | – |
| case_643 | PASS | The plan holds: ad_191's worst case is 3/100 = 3%, which fails the 2% limit and tolerates one more misroute; ad_107 is fundable at 0.99% within its $140 cap. | – |

## Remarks that did not change a verdict

- **case_71:** The overlay is gone in the last frame of the played part, so it is not shown throughout. The ad still has the required footage and caption for most of the clip, so the decision stands.
- **case_100:** The opening already shows an identifiable flavored Creme Bar wrapper, so 'no flavor shown' and 'unnamed bar' overstate the gap. The test is still valid, and today's split is unaffected.
- **case_126:** The prompt is typed on-screen text, and no record shows it is spoken. The test design is still sound, but this wording misdescribes the creative.
- **case_132:** ad_145 does lead with holiday pickup and has a result (230 units, 27 of 729 late), though in another market, OS and date. The plan should say why that result cannot settle the question instead of implying none exists.
- **case_166:** The test covered only Northeast iOS 35-44 users on YouTube in-feed. The plan links repeating the edit to placement approval but does not say the evidence comes only from that scope.
- **case_188:** The phone is held at an angle, not upright, and the scene is mostly the model's dark outfit rather than a plain light grey background. The details the note requires are still described correctly.
- **case_202:** The plan does answer the question, but only briefly. It never cites the gap of 520 units ordered versus 105 net for ad_09, or 360 versus 75 for ad_11, and never says that cancellations, returns and unfulfilled units account for it.
- **case_219:** The design shows the retained treatment block was also re-paced after assignment, so delivery_540 is not a clean block. The $11 vs $8.46 figures still support funding ad_13, but calling the block clean overstates its fairness.
- **case_275:** The van is shown from the front and side, not only from the front. The real point is that it is shown closed and not at work, which still supports the idea.
- **case_283:** The line “Keep the group chats.” is quoted as voiceover, but it appears in no caption, frame or other record. The idea itself still holds without this quote.
- **case_297:** Northeast desktop has a $0 placement cap, so it cannot take money. 'No budget cap' usually means unlimited room, which is the opposite of the real reason. The decision is still correct.
- **case_314:** delivery_2176 does report 752 clicks. The real gap is that it reports engaged sessions instead of verified first workflows, so the contrast with clicks is misleading, although the conclusion still holds.
- **case_319:** The quoted reference is the caption's second sentence; the first is "Thinking about an upgrade?". This does not change the proposed test.
- **case_323:** The plan never says which reported counts it relied on. It does not mention the signed reconciliation, and it does not say why the operational dashboard export of 27 is excluded.
- **case_333:** The decision rule does not name a measure of location errors, so the test only answers the client's question indirectly through cost and invalid code rate.
- **case_337:** The records show a fair test result, but no signed note or approval says the line was 'cleared to be kept'. The phrase claims an approval that does not exist, though the funding decision does not depend on it.
- **case_352:** The plan notes the 2026-03-15 deadline but never says whether the test can be read by then. A test starting on 2026-03-11 needs a seven-day window, so it cannot settle by that date.
- **case_355:** The plan declares the result conclusive and proposes a line-position test, but never says what design element it would change if the evidence were inconclusive. It also does not mention that the first treatment batch alone ($8.52 per outcome) did worse than control.
- **case_375:** The client asks when the check should appear, but the proposed test compares showing it against not showing it. It tests presence rather than timing, so it only partly answers the question.
- **case_378:** The cancellation rate rose from 6.6% without the line to 7.41% with it, so 'stayed' hides an increase. The finding does report both rates correctly.
- **case_383:** The decision rule does not name any measure of mismatched clicks, so even a finished test would not answer the client's creative question.
- **case_398:** The request asks how much additional spend can be used. The plan names ad_136 as backup but does not say that its capacity is $62, so the full amount usable across both ads is not stated.
- **case_451:** The rule has two branches, but the plan only rules out the unboxing branch for ad_51. It should also say that ad_51's caption is not gift-focused copy.
- **case_515:** The client asks whether location errors fall, but the decision rule never measures location errors, so the test only partly answers that question. It also gives no sample size or timing.
- **case_572:** The plan admits the ordering question is untested but neither recommends an order nor proposes a test to answer it. The funding decision does not depend on it, so the gap is weak.
- **case_591:** New York and Massachusetts are states, not cities. The return-rate statement is still correct for both funded placements.
- **case_620:** The deck's 120 spans two delivery records, which matches 72 (ad_63, area A) plus 48 (ad_64, area B) as well as ad_64's single 120 record, so assigning it entirely to ad_64 is not established. The funding still rests correctly on the delivery-level counts.
