"""The rules the solver applies, and the wording that repeats a request field.

ENFORCED rules become constraints. Everything else in a request is typed by compiler.py. A free-text slot must not
swallow an addition (compiler.RIDER). Nothing here depends on a case ID.
"""
from __future__ import annotations

import re

from .textrules import MONTHS

_MONTH = "(?:" + "|".join(MONTHS) + ")"
_AMOUNT = r"\$(?P<usd>\d[\d,]*(?:\.\d+)?)"
_PCT = r"(?P<pct>\d+(?:\.\d+)?)%"
# Free words inside a construction. None of these may introduce a new rule.
_BARRED = (r"(?<![\w-])(?:only|not|never|no|nothing|none|except|unless|but|must|don[’']t|cannot|can[’']t|exclude[ds]?|excluding|"
           r"avoid|skip|without|instead|at most|at least|more than|less than|maximum|minimum|evenly|equally)(?![\w-])")
X = rf"(?:(?!{_BARRED})[^.;?!$%])*?"

# name, constraint type, pattern. The first group of rules feeds solvers.py through textrules.parse_request.
ENFORCED = [
    ("min_outcomes", "min_outcomes", r"Require at least (?P<n>\d+) confirmed outcomes before funding an unproven option\."),
    ("shared_cap_amount", "shared_cap", r"The shared cap published and effective on \d{4}-\d\d-\d\d (?:was|is) " + _AMOUNT + r"\."),
    ("shared_cap_ads", "shared_cap", r"The shared cap covers (?P<a>ad_\d+) and (?P<b>ad_\d+) together\."),
    ("signed_values", "ad_values", r"The signed contribution terms published and effective on \S+ are \$[\d.]+"
                                   r"(?: per qualifying unit)? for ad_\d+ and \$[\d.]+(?: per qualifying unit)? for ad_\d+\."),
    ("single_block", "single_booking", r"Book at most one complete block at its signed amount\."),
    ("no_partial", "single_booking", r"No partial blocks\."),
    ("full_budget", "single_booking", r"Use at most one and leave the budget unallocated if neither offers positive net value\."),
    ("alternatives", "single_booking", r"The reservations are full-budget alternatives\."),
    ("fixed_options", "bundle", r"(?:Seattle video|Boston text): spend \$\d+ on ad_\d+ in \w+ for \d+ qualifying orders from "
                                r"\d+ installs with \d+ expected uninstalls?\."),
    ("pack_option", "bundle", r"Two-market bundle: spend \$\d+ on \w+ ad_\d+ for \d+ qualifying orders and \$\d+ on \w+ "
                              r"ad_\d+ for \d+\."),
    ("pack_risk", "bundle", r"The bundle projects \d+ uninstall from \d+ Seattle installs and \d+ from \d+ Boston installs\."),
    ("zero_live_mode", "zero_metric", r"Require zero live-mode misroutes in the separate live-mode routing review\."),
    ("both_checks", "zero_metric", r"Spend only if both safety checks pass\."),
    ("market_cap", "per_market_cap", r"There is also a " + _PCT + r" uninstall cap in every funded market\."),
    ("test_if_zero", "test_condition", r"(?:Account note: )?Recommend a follow-up creative test for ad_\d+ only if the "
                                       r"current cohort has a settled count of zero\."),
    ("placement", "creative_condition", r"Placement approval requires the shipped creative to use (?:(?!\b(?:and never|and do|but|except|unless|only)\b)"
                                       r"[^.;$%])+\."),
    ("crop", "creative_condition", r"The creative team can ship a signed placement crop before the deadline: display only "
                                   r"the top \d+% of the image, and keep the copy and CTA unchanged\."),
    ("full_image", "creative_condition", r"The storefront image must run in full because production is locked until after "
                                         r"the deadline\."),
    ("rollout_art", "creative_condition", r"A rollout ad can use " + X + r" copy with a creative that shows the correct "
                                          r"location or displays no other store address\."),
    ("no_alt_art", "creative_condition", r"No alternate artwork, crop, or text-only version is approved for this flight\."),
    ("no_other_change", "creative_condition", r"No other asset changes are approved\."),
    ("test_floor", "test_floor", r"A useful comparison requires at least \$[\d.]+ of media per arm(?: plus a one-time "
                                 r"\$[\d.]+ setup fee)?\."),
    ("per_arm_phrase", "test_floor", r"\$[\d.]+-per-arm minimum"),
    ("test_slot", "test_floor", r"The release-notes team can reserve an experiment at \$[\d.]+ of media for each arm\."),
    ("worst_case_rule", "worst_case", r"Require the Spanish variant[’']s worst-case rate to be at or below the " + _PCT
                                      + r" limit before spending today\."),
]

# Wording that must agree with a structured field of the request row.
RESTATES_LIMIT = [
    ("<=", r"caps the " + X + r" rate at " + _PCT),
    (">=", r"The audited rate must be at least " + _PCT + r"\."),
    ("<=", r"Apply the " + _PCT + r" secondary limit to the rollout using its combined projected uninstall and install counts\."),
    (None, r"The signed plan uses the account-wide " + _PCT + r" rate for rollout approval\."),
]
RESTATES_BUDGET = [
    r"(?:The client|[A-Z][\w &]+) has " + _AMOUNT + r" (?:left|to commit)",
    r"(?:split|divide|commit the last|where should the next|get the next|earns the next|borrow that angle for the) " + _AMOUNT,
    r"(?:with|from the) " + _AMOUNT + r" (?:available|on hand)",
    r"We can run one more " + _AMOUNT + r" block",
]

# A rule family whose wording is present but whose parameters were not read is uninterpretable, not absent.
TRIGGERS = {
    "min_outcomes": r"confirmed outcomes|verified results",
    "shared_cap": r"shared cap|combined (?:budget|cap)",
    "single_booking": r"complete block|partial blocks|full-budget alternatives|fixed-price package",
    "bundle": r"fixed booking options|two-market bundle",
    "per_market_cap": r"(?:every|each|any) funded market|cap in every",
    "zero_metric": r"(?:require|only if)[^.]*zero (?:live-mode )?(?:misroutes|routing errors)|safety checks",
    "test_condition": r"only if .* count of zero",
    "test_floor": r"\$[\d.]+[ -](?:of media )?(?:per|for each)[ -](?:test )?arm|minimum[^.]*per[ -](?:test )?arm",
    "worst_case": r"worst-case",
}

SUPPORTED_TYPES = sorted({kind for _, kind, _ in ENFORCED})
