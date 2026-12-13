"""The only model-dependent steps: judging delivered media against written conditions, and drafting ideas."""
from __future__ import annotations

import os
import re
import threading
import subprocess

from . import config, textrules, verify
from .data import Case, Pair, Store
from .llm import LLM, media_part


def _run(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


_CLIPS = threading.Lock()


def _build(arguments: list[str], target) -> None:
    """Run ffmpeg into a temporary file, so a concurrent reader never sees half a clip."""
    with _CLIPS:
        if not target.exists():
            temporary = target.with_name("part-" + target.name)
            _run([*arguments, str(temporary)])
            os.replace(temporary, target)


def media_parts(store: Store, ad_id: str, window: tuple[int, int] | None = None,
                crop_top_pct: int | None = None) -> tuple[str, list[dict]]:
    """Describe and attach exactly what was served: trimmed video with audio, or the listed images."""
    paths = [p.strip() for p in (store.ads[ad_id]["media_path"] or "").split("\n") if p.strip()]
    if not paths:
        return "no image or video (text-only ad: the caption and button above are the whole creative)", []
    clips = config.CACHE_DIR / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    notes, parts = [], []
    for path in paths:
        source = config.DATASET / path
        if source.suffix.lower() == ".mp4":
            start, end = (window[0] / 1000, window[1] / 1000) if window else (0.0, None)
            target = clips / f"{source.stem}_{int(start * 1000)}_{'end' if end is None else int(end * 1000)}.mp4"
            if not target.exists():
                cut = ["-ss", f"{start}"] + (["-to", f"{end}"] if end is not None else [])
                _build([*cut, "-i", str(source), "-vf", "scale=-2:480", "-c:v", "libx264", "-crf", "30",
                        "-c:a", "aac", "-b:a", "48k", "-bitexact"], target)
            notes.append("video with audio, " + (f"only the served portion {start:.2f}s to {end:.2f}s of the original"
                                                 if window else "full length"))
            parts.append(media_part("video/mp4", target.read_bytes()))
        else:
            data = source.read_bytes()
            if crop_top_pct:
                target = clips / f"{source.stem}_top{crop_top_pct}.jpg"
                if not target.exists():
                    _build(["-i", str(source), "-vf", f"crop=iw:ih*{crop_top_pct}/100:0:0", "-frames:v", "1"], target)
                data = target.read_bytes()
                notes.append(f"still image cropped to the top {crop_top_pct}%")
            else:
                notes.append("still image")
            parts.append(media_part("image/jpeg", data))
    return "; ".join(notes), parts


def _ad_block(store: Store, ad_id: str, window, crop=None) -> list[dict]:
    ad = store.ads[ad_id]
    note, parts = media_parts(store, ad_id, window, crop)
    header = (f"\n=== Candidate {ad_id} ===\nCaption: {ad['ad_copy'] or '(none)'}\nButton: {ad['cta'] or '(none)'}\n"
              f"Attached media: {note}")
    return [{"text": header}, *parts]


def approved_crop(case: Case, condition: str) -> int | None:
    """A top-of-image crop approved by the request or the signed note, unless the request forbids it."""
    if case.spec.get("full_image_only"):
        return None
    found = re.search(r"top (\d+)% of (?:the|its) (?:image|height)", condition)
    return case.spec.get("crop_top_pct") or (int(found.group(1)) if found else None)


def gate(store: Store, llm: LLM, case: Case, skip=()) -> dict:
    """Check each delivered creative against the placement condition that applies at the cutoff."""
    wanted: dict[str, list[Pair]] = {}
    for pair in case.pairs:
        if pair.scope["max_spend_usd"] == 0 or (pair.ad_id, pair.scope_id) in skip:
            continue
        conditions = []
        if pair.requirement:
            conditions.append(textrules.requirement_text(pair.requirement["reason"]))
        if case.spec.get("placement_requirement"):
            conditions.append(f"The shipped creative must use the {case.spec['placement_requirement']}.")
        if case.spec.get("request_condition"):
            conditions.append(case.spec["request_condition"])
        if conditions:
            wanted.setdefault(" ".join(conditions), []).append(pair)
    results: dict = {}
    for condition, pairs in wanted.items():
        crop = approved_crop(case, condition)
        parts = [{"text": (
            "You check advertising creatives against a signed placement condition. Judge only what is delivered "
            "below: the caption, the button and the attached media (videos are already trimmed to the portion that "
            "actually played). Do not assume anything that is not visible or audible. Judge each candidate "
            "independently; several or none may pass. A condition that names a creative (for example a season explainer "
            "or a product-gift message) describes its theme and message, which the caption and visuals may convey "
            "together; it is not a required title, so pass the candidate that matches that description.\n"
            "Condition: " + condition +
            ("\nA signed crop of the still is approved; judge the cropped image shown." if crop else "") +
            '\nReturn JSON {"candidates":[{"ad_id":str,"passes":bool,"evidence":str (the specific line of copy, image '
            'detail or moment that decides it),"clip_seconds":[start,end] or null (position within the attached clip),'
            '"must_keep":str (the visual or wording cue a refresh has to retain)}]}')}]
        shown = {}
        for pair in sorted(pairs, key=lambda p: (p.ad_id, p.scope_id)):
            if pair.ad_id not in shown:
                shown[pair.ad_id] = pair.window
                parts += _ad_block(store, pair.ad_id, pair.window, crop)
        answer, meta = llm.json("gate", parts, max_tokens=4096)
        verdicts = _verdicts(answer, set(shown))
        if verdicts is None:
            llm.forget(meta["key"])  # never keep an unusable reply in the cache
            raise ValueError("gate reply does not give one verdict per candidate")
        for pair in pairs:
            verdict = verdicts[pair.ad_id]
            results[(pair.ad_id, pair.scope_id)] = {
                "passes": verdict["passes"], "evidence": str(verdict.get("evidence", "")),
                "must_keep": str(verdict.get("must_keep", "")), "condition": condition,
                "reference": _reference(verdict.get("clip_seconds"), shown[pair.ad_id]),
                "note": pair.requirement["limit_id"] if pair.requirement else None, "model": meta["model"]}
    return results


def _verdicts(answer: dict, wanted: set[str]) -> dict | None:
    """One boolean verdict per requested ad, tolerating a misnamed ID field."""
    found = {}
    for item in answer.get("candidates") or []:
        if not isinstance(item, dict) or not isinstance(item.get("passes"), bool):
            return None
        ids = [v for v in [item.get("ad_id"), *item.values()] if isinstance(v, str) and v in wanted]
        if not ids or ids[0] in found:
            return None
        found[ids[0]] = item
    return found if set(found) == wanted else None


def _clock(seconds: float) -> str:
    return f"{int(seconds // 60):02d}:{seconds % 60:04.1f}"


def _reference(clip_seconds, window) -> str | None:
    """Convert a position in the trimmed clip to a timestamp in the original video."""
    try:
        start, end = float(clip_seconds[0]), float(clip_seconds[1])
    except (TypeError, ValueError, IndexError, KeyError):
        return None
    offset = window[0] / 1000 if window else 0.0
    if window:
        end = min(end, window[1] / 1000 - offset)
    if start < 0 or end < start:
        return None
    return f"{_clock(offset + start)}–{_clock(offset + end)}"


def _segment_lines(store: Store, pair: Pair, as_of: str) -> list[str]:
    lines = []
    for delivery_id in pair.delivery_ids:
        for s in store.segments.get(delivery_id, []):
            if s["reported_on"] <= as_of:
                clicks = "not reported" if s["cta_clicks"] is None else s["cta_clicks"]
                lines.append(f"{s['segment_report_id']}: {s['segment_start_ms']}-{s['segment_end_ms']} ms, "
                             f"{s['playbacks_at_start']} starts, {s['playbacks_at_end']} reached end, CTA clicks {clicks}")
    return lines


def _sources(store: Store, prompt: str, lead: Pair, peer_ad: str | None) -> str:
    ads = [store.ads[a] for a in (lead.ad_id, peer_ad) if a]
    return prompt + " " + " ".join(f"{a['ad_copy'] or ''} {a['cta'] or ''}" for a in ads)


def idea(store: Store, llm: LLM, case: Case, lead: Pair, peer_ad: str | None, finding: str,
         condition: str | None) -> dict | None:
    """One grounded creative suggestion. Returns None if the reply introduces unsupported figures."""
    spec, request = case.spec, case.request
    segments = _segment_lines(store, lead, request["as_of"])
    task = ("Write a brief for one new still-image ad: scene, headline and call to action."
            if spec["new_brief"] else "Suggest exactly one change to one creative element, to be tested later.")
    text = ("You advise a marketing agency. " + task + " Base it only on the material below. Do not state or predict "
            "performance figures. Do not invent offers, prices, dates or product claims.\n"
            f"Client request: {request['question']}\nBrief:\n{store.brief(request['campaign_id'])}\n"
            + (f"Draft creative question to address: {spec['draft_question']}\n" if spec.get("draft_question") else "")
            + (f"Placement condition that must still be met: {condition}\n" if condition else "")
            + (f"Completed comparison: {finding}\n" if finding else "")
            + ("Video segment report (ms of original video):\n" + "\n".join(segments) + "\n" if segments else "")
            + (f"The second candidate ({peer_ad}) is a peer's ad: borrow one detail, never its performance. Name the borrowed "
               "detail in reason and quote it in reference.\n" if peer_ad else "")
            + 'First note what the current ad already shows or says; your change must differ from it. A client or designer claim '
              'about why something worked is a hypothesis, not a fact. If a draft creative question is given, test exactly '
              'that. If something the request or question mentions is not visible or audible in the attached media, say so in '
              '"current" and propose adding it; never say the ad already shows it. "element" is a plain name such as opening shot or first caption line, never a record ID.\n'
            + 'Return JSON {"current":str (what the ad does now for that element),"element":str,"proposed_change":str (an imperative sentence),"short_change":str (a noun phrase '
              'completing "the ad with ..."),"reference":str (exact quoted copy, image detail or timestamp that informed '
              'it),"reason":str (one sentence)}')
    if spec["new_brief"]:
        text = text.split("First note what")[0] + (
            'Return JSON {"scene":str (what the viewer sees),"headline":str,"cta":str (button label),'
            '"reference":str (exact quoted copy or image detail you borrowed or built on),"reason":str (one sentence on '
            'how it helps bring the intended buyer to the success event)' + (
                ',"borrowed_detail":str (the one detail seen in the peer ad that you reused)' if peer_ad else '') + '}')
    parts = [{"text": text}, *_ad_block(store, lead.ad_id, lead.window)]
    if peer_ad:
        parts += _ad_block(store, peer_ad, None)
    answer, meta = llm.json("creative", parts, max_tokens=2048)
    # Unsupported claims get one repair attempt, then the draft is discarded.
    checked = {"media_paths": store.ads[lead.ad_id]["media_path"], "window": lead.window,
               "sources": _sources(store, text, lead, peer_ad), "current_copy": store.ads[lead.ad_id]["ad_copy"] or "",
               "client_text": " ".join((request["question"], store.brief(request["campaign_id"]),
                                        store.ads[lead.ad_id]["ad_copy"] or ""))}
    found = verify.problems(answer, **checked)
    if found:
        note = {"text": "\nYour previous reply was rejected: " + "; ".join(found) + ". Reply again, fixing that."}
        answer, meta = llm.json("creative", [*parts, note], max_tokens=2048)
        if verify.problems(answer, **checked):
            return None
    if spec["new_brief"]:
        needed = ("scene", "headline", "cta") + (("borrowed_detail",) if peer_ad else ())
        if not all(isinstance(answer.get(k), str) and answer[k].strip() for k in needed):
            llm.forget(meta["key"])
            return None
        brief = (f"New still image. Scene: {answer['scene'].strip().rstrip('.')}. Headline: "
                 f"“{answer['headline'].strip()}”. Button: {answer['cta'].strip().rstrip('.')}.")
        if peer_ad:
            brief += f" Borrowed from the peer ad: {answer['borrowed_detail'].strip().rstrip('.')}."
        answer.update({"element": "new still-image brief", "proposed_change": brief, "short_change": "the new brief"})
    if not all(isinstance(answer.get(k), str) and answer[k].strip() for k in
               ("element", "proposed_change", "short_change", "reference", "reason")):
        return None
    allowed = set(re.findall(r"\d+", text + " ".join(store.ads[a]["ad_copy"] or "" for a in (lead.ad_id, peer_ad) if a)))
    written = " ".join(answer[k] for k in ("proposed_change", "short_change", "reason"))
    if set(re.findall(r"\d+", written)) - allowed or re.search(r"(ad|video-segment|delivery)[-_]\d+", answer["element"]):
        return None
    current = str(answer.get("current", "")).strip().rstrip(".")
    if not str(answer.get("reason", "")).strip():
        return None
    result = {k: str(answer[k]).strip() for k in ("element", "proposed_change", "short_change", "reference", "reason")}
    if current and not set(re.findall(r"\d+", current)) - allowed:
        result["reason"] = f"Today: {current}. {result['reason']}"
    return {**result, "model": meta["model"]}
