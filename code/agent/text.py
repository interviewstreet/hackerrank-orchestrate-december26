"""Plain-language labels and number formatting."""

import re
from datetime import date

from .metrics import money, r2

EVENTS = {  # success_event -> (singular, plural)
    "net_fulfilled_featured_apple_unit": ("net fulfilled Apple unit", "net fulfilled Apple units"),
    "fulfilled_first_app_order_from_new_install": ("fulfilled first app order", "fulfilled first app orders"),
    "first_fulfilled_attributed_app_order": ("fulfilled first app order", "fulfilled first app orders"),
    "fulfilled_featured_multipack_order": ("fulfilled multipack order", "fulfilled multipack orders"),
    "confirmed_eligible_gift_claim": ("confirmed gift claim", "confirmed gift claims"),
    "retained_eligible_fold8_switcher_order": ("retained Fold8 switcher order", "retained Fold8 switcher orders"),
    "retained_eligible_playset_order": ("retained playset order", "retained playset orders"),
    "first_confirmed_two_channel_cross_post": ("confirmed two-channel announcement", "confirmed two-channel announcements"),
    "attended_qualified_token_spend_demo": ("attended qualified demo", "attended qualified demos"),
    "verified_eligible_in_store_purchase": ("receipt-verified purchase", "receipt-verified purchases"),
    "confirmed_eligible_kit_request": ("confirmed kit request", "confirmed kit requests"),
    "unique_confirmed_ai_factory_guide_download": ("confirmed guide download", "confirmed guide downloads"),
    "unique_confirmed_intended_guide_download": ("confirmed guide download", "confirmed guide downloads"),
    "four_distinct_lines_active_and_ports_complete": ("completed four-line household", "completed four-line households"),
    "verified_first_sandbox_campaign_published": ("verified sandbox publish", "verified sandbox publishes"),
    "fulfilled_paid_featured_tiramisu_drink_order": ("fulfilled drink order", "fulfilled drink orders"),
    "eligible_attributed_first_app_open": ("eligible first app open", "eligible first app opens"),
    "first_submitted_review_of_passing_agent_change": ("first passing review", "first passing reviews"),
    "retained_eligible_coastal_collection_order": ("retained Coastal order", "retained Coastal orders"),
    "retained_eligible_air_monarch_iv_order": ("retained Air Monarch IV order", "retained Air Monarch IV orders"),
    "retained_eligible_soundgear_clips_order": ("retained Soundgear Clips order", "retained Soundgear Clips orders"),
    "first_paid_delivered_eligible_app_order": ("delivered first app order", "delivered first app orders"),
    "retained_order_with_featured_creme_bar": ("retained Creme Bar order", "retained Creme Bar orders"),
    "first_completed_assigned_test_mode_checkout": ("completed test-mode checkout", "completed test-mode checkouts"),
    "attended_eligible_kangoo_e_tech_test_drive": ("attended E-Tech drive", "attended E-Tech drives"),
    "retained_eligible_stack_case_order": ("retained Stack Leatherette order", "retained Stack Leatherette orders"),
    "first_completed_eligible_trade_in_estimate": ("eligible trade-in estimate", "eligible trade-in estimates"),
    "first_verified_assigned_workflow_after_install": ("verified first workflow", "verified first workflows"),
    "fulfilled_eligible_first_grocery_order": ("fulfilled first grocery order", "fulfilled first grocery orders"),
    "verified_first_published_working_project": ("verified first project", "verified first projects"),
}
METRICS = {
    "late_gift_fulfillment_rate": "late-fulfillment rate",
    "seven_day_uninstall_rate": "seven-day uninstall rate",
    "stock_related_cancellation_rate": "stock-cancellation rate",
    "rejected_eligible_area_claim_rate": "claim-rejection rate",
    "eligible_fold8_return_rate": "return rate",
    "late_gift_delivery_rate": "late-delivery rate",
    "two_channel_publication_failure_rate": "publication-failure rate",
    "qualified_demo_no_show_rate": "no-show rate",
    "invalid_campaign_code_rate": "invalid-code rate",
    "kit_eligibility_rejection_rate": "eligibility-rejection rate",
    "failed_guide_delivery_rate": "failed-delivery rate",
    "number_transfer_failure_rate": "transfer-failure rate",
    "first_sandbox_publish_failure_rate": "publish-failure rate",
    "paid_pickup_cancellation_rate": "cancellation rate",
    "install_eligibility_rejection_rate": "eligibility-rejection rate",
    "first_exercise_test_failure_rate": "test-failure rate",
    "coastal_collection_return_rate": "return rate",
    "eligible_air_monarch_iv_return_rate": "return rate",
    "eligible_soundgear_clips_return_rate": "return rate",
    "first_order_delivery_failure_rate": "delivery-failure rate",
    "featured_bar_substitution_rate": "substitution rate",
    "approved_poster_share_of_qr_entries": "approved-poster share",
    "live_mode_misrouting_rate": "live-mode misrouting rate",
    "dealer_no_show_rate": "no-show rate",
    "eligible_case_return_rate": "return rate",
    "invalid_estimate_rate": "invalid-estimate rate",
    "workflow_verification_failure_rate": "verification-failure rate",
    "substitution_rate": "substitution rate",
    "post_publish_verification_failure_rate": "verification-failure rate",
    "correct_practice_org_share_of_workflow_starts": "correct-organization share",
    "target_company_share_of_booked_demos": "target-company share",
    "intended_audience_share_of_delivered_guides": "intended-audience share",
    "first_attempt_assigned_test_link_share": "first-attempt test-link share",
}


STEPS = {  # early funnel steps, plural
    "air_monarch_order_placed": "orders placed",
    "announcement_scheduled": "scheduled announcements",
    "assigned_test_checkout_started": "test checkouts started",
    "attributed_new_app_install": "new app installs",
    "attributed_new_copilot_app_install": "new Copilot app installs",
    "attributed_new_install": "new installs",
    "case_order_placed": "case orders placed",
    "coastal_order_placed": "orders placed",
    "demo_booked": "demo bookings",
    "eligible_app_install": "app installs",
    "eligible_kangoo_e_tech_test_drive_booked": "test-drive bookings",
    "featured_bar_order_placed": "bar orders placed",
    "featured_drink_order_placed": "drink orders placed",
    "featured_fold8_order_placed": "Fold8 orders placed",
    "featured_units_ordered": "units ordered",
    "first_app_order_started": "first orders started",
    "first_grocery_cart_started": "grocery carts started",
    "gift_claim_started": "gift claims started",
    "guide_form_submitted": "guide forms submitted",
    "household_switch_started": "household switches started",
    "intended_guide_delivery_attempt": "guide delivery attempts",
    "kit_request_started": "kit requests started",
    "parlour_directions_tap": "directions taps",
    "playset_order_placed": "playset orders placed",
    "retailer_order_started": "retailer orders started",
    "sandbox_campaign_draft_created": "sandbox drafts created",
    "soundgear_order_placed": "orders placed",
    "starter_project_created": "starter projects created",
    "starter_review_opened": "starter reviews opened",
    "test_drive_booked": "test-drive bookings",
    "trade_in_estimate_started": "estimates started",
    "engagement_interaction": "interactions",
    "outbound_click": "outbound clicks",
    "landing_engaged_session": "engaged landing sessions",
    "next_step_started": "next steps started",
}


def step(name):
    return STEPS.get(name, name.replace("_", " ") + "s")


def event(name, n=2):
    s, p = EVENTS.get(name, (name.replace("_", " "), name.replace("_", " ") + "s"))
    return s if n == 1 else p


def metric(name):
    return METRICS.get(name, name.replace("_", " "))


def cap1(s):
    return s[:1].upper() + s[1:]


def usd(x):
    x = r2(x)
    if x < 0:
        return "-" + usd(-x)
    return f"${int(x):,}" if x == int(x) else f"${x:,.2f}"


def pct(x):
    x = r2(x)
    return f"{int(x)}%" if x == int(x) else f"{x:.2f}%"


def day(iso):
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}"


def limit_text(op, lim):
    return f"at or below {pct(lim)}" if op == "<=" else f"at or above {pct(lim)}"


def join(items):
    items = list(items)
    if len(items) < 2:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def clock(ms):
    s = ms / 1000
    return f"00:{int(s):02d}" if s == int(s) else f"00:{s:04.1f}"


__all__ = ["event", "step", "metric", "usd", "pct", "day", "limit_text", "join", "clock", "cap1", "money", "r2"]


MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}
LANGUAGES = {"en": "English", "es": "Spanish", "te": "Telugu", "mr": "Marathi", "hi": "Hindi"}


def stated_date(text, as_of):
    """The first date written as "January 31" or "2026-01-31", read as the next one on or after `as_of`."""
    m = re.search(r"\b(\d{4}-\d\d-\d\d)\b|\b(" + "|".join(MONTHS) + r") (\d{1,2})\b", text)
    if not m:
        return None
    if m[1]:
        return m[1]
    year = int(as_of[:4])
    d = date(year, MONTHS.index(m[2]) + 1, int(m[3]))
    return (d if d.isoformat() >= as_of else d.replace(year=year + 1)).isoformat()


def count_word(text):
    return int(text) if text.isdigit() else NUMBERS[text.lower()]


def language(copy, scope_language="en"):
    """The language a piece of copy is written in. Scripts settle most cases, and the placement's language separates those that share one."""
    here = scope_language.split("-")[0]
    if re.search(r"[\u0c00-\u0c7f]", copy):
        return "Telugu"
    if re.search(r"[\u0900-\u097f]", copy):
        return LANGUAGES.get(here, "Hindi") if here in ("mr", "hi") else "Hindi"
    words = set(re.findall(r"[a-zà-ÿ]+", copy.lower()))
    spanish, english = len(words & {"el", "la", "de", "tu", "una", "un", "para", "como", "en", "y"}), len(
        words & {"the", "your", "a", "to", "and", "for", "of", "in", "you", "with"}
    )
    return "Spanish" if spanish > english else "English"
