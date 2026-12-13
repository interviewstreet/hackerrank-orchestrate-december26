"""A hand-written answer key for the placement checks. The agent never reads it.

A coding agent wrote it during development by viewing every file. It links each placement requirement in the dataset to what
the ad must show, so `models.py` can measure how often the models are right. It covers this dataset only.
"""

import json
import re
from pathlib import Path

LIB = json.loads((Path(__file__).parent / "creative_facts.json").read_text(encoding="utf8"))
MIN_VISIBLE_MS = 500

# (pattern in the signed note, tags the served creative must show, tags or text it must not show)
HANDOFF_RULES = [
    (r"maximum 4-second video slot", ["max_4s", "order_ahead_line"], []),
    (r"visible working pickup-time selector", ["pickup_selector"], []),
    (r"show a working pickup-time choice in the video itself", ["order_ahead_line", "pickup_selector"], []),
    (r"caption-only placement", ["text_only", "copy:pickup time", "cta:install now"], []),
    (r"“Samsung presents” introduction", ["samsung_presents"], []),
    (r"explicitly labeled Quick Share", ["quick_share_screen"], []),
    (r"unpriced bring-your-own-phone creative", ["same_phones_line"], ["price_card"]),
    (r"starting monthly price and four-line qualifier", ["price_card"], []),
    (r"original group-chat problem", ["group_chat_problem"], []),
    (r"populated weekly shift schedule", ["weekly_schedule"], []),
    (r"forward-facing outdoor running footage", ["forward_run", "training_caption"], []),
    (r"side-on view that makes the position of the blue open-ear clip", ["side_profile_clip"], []),
    (r"actual automation setup dialog", ["setup_dialog"], []),
    (r"generated draft with its Highlights section", ["release_notes_highlights"], []),
    (r"visible payment-method list", ["checkout_methods"], []),
    (r"purple Payment Links title card", ["title_card"], []),
    (r"green-sweater discussion shot with the laptop out of frame", ["green_sweater_discussion", "laptop_out"], []),
    (r"presenter visibly at an open laptop", ["laptop_presenter"], []),
    (r"train rider visibly holding it", ["rider_holding_bar"], []),
    (r"legible Salted Caramel Creme wrapper", ["salted_caramel_wrapper"], []),
    (r"visible cover must be the general edition", ["general_cover"], ["finserv_cover"]),
    (r"cleared only the financial-services PDF", ["finserv_cover"], []),
    (
        r"written anchoring safety headline and model-check caption",
        ["anchoring_headline", "copy:check your dresser model"],
        ["tilted_dresser"],
    ),
    (r"actual image shows the tilted dresser", ["tilted_dresser"], []),
    (r"dark device hero", ["dark_device"], ["silver_device"]),
    (r"light silver device hero", ["silver_device"], ["dark_device"]),
    (r"only the English body copy", ["lang:en"], []),
    (r"offer explanation in Telugu body copy", ["lang:te"], []),
    (r"white SKU display is the only approved", ["white_shoe", "contrast_swoosh"], []),
    (r"reserved for the all-black shoe", ["black_shoe"], []),
    (r"shared meal table visibly on screen", ["meal_table"], []),
    (r"solo kitchen-counter sequence", ["kitchen_counter"], ["meal_table"]),
    (r"team, project or key-level ownership breakdown", ["ownership_breakdown", "cta:learn more"], []),
    (r"provider and model as the dimensions", ["provider_model_breakdown", "cta:request a demo"], []),
    (r"single served cocoa-topped cup", ["single_cup", "cocoa_top"], ["matcha", "two_cups"]),
    (r"both matcha presentations together", ["matcha", "two_cups", "green_top"], ["single_cup"]),
    (r"accepts exactly one image", ["single_image", "dark_red_in_hand", "camera_cutout"], ["multi_color_cover"]),
    (r"full Stack Leatherette gallery", ["gallery", "multi_color_cover", "dark_red_in_hand"], ["single_image"]),
    (r"silent graphic cut", ["graphic_card", "gift_promise", "search_line"], ["live_performer"]),
    (r"live postal booth is cleared", ["postal_sign", "message_board"], ["graphic_card"]),
    (r"consideration page uses Learn More", ["cta:learn more", "copy:e-tech electric work for your next route"], []),
    (r"direct-booking flight uses Book Now", ["cta:book now", "e_tech_title"], []),
]
CUE_RULES = [
    ("AirPods Max 2 creative", ["airpods_max_2"]),
    ("Apple Watch close-up", ["apple_watch"]),
    ("AI factory build and infrastructure guide message", ["ai_factory_build", "copy:infrastructure"]),
    ("cost and capacity sizing guide message", ["copy:cost and capacity"]),
    ("Country Home play-focused creative", ["country_home"]),
    ("Cozy Cottage unboxing or gift-focused copy", ["cozy_cottage"]),
    ("calendar-first text proof with no checklist", ["copy:open on the calendar", "!copy:checklist"]),
    ("scheduled-post preview wording with checklist", ["copy:scheduled post preview", "copy:checklist"]),
    ("Battle Royale first-session explainer", ["battle_royale"]),
    ("football-season first-app-session explainer", ["football_season", "copy:first session"]),
    ("festive get-together multipack video", ["festive_montage", "copy:getting together"]),
    ("weekend retailer availability multipack video", ["copy:weekend"]),
    ("Panchvati, Nashik parlour wording and storefront creative", ["storefront", "copy:panchvati"]),
    ("Parbhani participating parlour wording and storefront creative", ["storefront", "copy:parbhani"]),
    ("early-access drop wording and visual", ["early_access", "copy:early-access"]),
    ("first app order browsing wording and visual", ["phone_in_hand", "copy:browse"]),
    ("Coastal Collection open-ear earbuds still", ["open_earbuds"]),
    ("QuietComfort Coastal Collection headphones creative", ["quietcomfort"]),
    ("first sandbox publish walkthrough copy", ["copy:from draft to published"]),
    ("views-without-conversions creative and copy", ["views_without_conversions"]),
]


def media_key(ad):
    path = ad.get("media_path") or ""
    if not path:
        return None
    paths = path.split("\n")
    p = paths[0].replace("media/", "", 1)
    if "dailyobjects/stack-leatherette-fit" in p:
        return "dailyobjects/stack-leatherette-fit-and-finish-" + ("gallery" if len(paths) > 1 else "single")
    if "chagee/" in p and len(paths) > 1:
        return "chagee/gallery"
    hits = [k for k in LIB["media"] if p.startswith(k)]
    return max(hits, key=len) if hits else None


def facts(ad):
    k = media_key(ad)
    return LIB["media"].get(k) if k else None


def visible(ad, window=None):
    """Tags visible in the served window, plus the timeline rows that prove them."""
    f = facts(ad)
    if f is None:
        return {"text_only"}, []
    if f["kind"] == "image":
        return set(f["tags"]), []
    a, b = window or (0, 10**9)
    tags, rows = set(), []
    for r in f["timeline"]:
        if min(b, r["end_ms"]) - max(a, r["start_ms"]) >= MIN_VISIBLE_MS:
            tags |= set(r["tags"])
            rows.append(r)
    if window and b - a <= 4000:
        tags.add("max_4s")
    return tags, rows


def has(ad, tags, need):
    if need.startswith("!"):
        return not has(ad, tags, need[1:])
    if need.startswith("copy:"):
        return need[5:] in (ad["ad_copy"] or "").lower()
    if need.startswith("cta:"):
        return (ad["cta"] or "").lower() == need[4:]
    if need.startswith("lang:"):
        telugu = bool(re.search(r"[\u0c00-\u0c7f]", ad["ad_copy"] or ""))
        return telugu if need == "lang:te" else not telugu
    return need in tags


def requirement(note):
    for pat, need, ban in HANDOFF_RULES:
        if re.search(pat, note or ""):
            return need, ban
    return None


def check(ad, need, ban, window=None):
    """Returns (ok, proof rows, reasons it fails)."""
    tags, rows = visible(ad, window)
    miss = [n for n in need if not has(ad, tags, n)]
    hit = [n for n in ban if has(ad, tags, n)]
    key = [r for r in rows if set(r["tags"]) & set(need)]
    return not miss and not hit, key, miss + ["shows " + h for h in hit]


def cue_needs(cue):
    for name, need in CUE_RULES:
        if name == cue:
            return need
    return []  # a cue with no written facts is left to the vision models


def verdict(ad, check):
    """Whether the ad meets the requirement by this key, or None when the key does not cover it."""
    need = (cue_needs(check["requirement"]), []) if check["cue"] else requirement(check["requirement"])
    return globals()["check"](ad, *need, tuple(check["window_ms"]) if check["window_ms"] else None)[0] if need and need[0] else None
