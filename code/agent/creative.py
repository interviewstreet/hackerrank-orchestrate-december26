"""Asks Claude to look at creatives, and checks every answer before it is used.

`check_creative` decides if an ad meets a placement's conditions. `describe`
makes reusable tags. Neither one is told about costs or results.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import config
from .claude import BAD_ANSWER, Claude, ClaudeError, Content, Image, Recorder
from .data import Delivery
from .media import Served, file_images, served_media

MET = "met"
NOT_MET = "not_met"
UNCLEAR = "unclear"


@dataclass(frozen=True)
class Condition:
    """One sentence that a creative must satisfy, quoted from a signed record."""

    id: str
    quote: str


@dataclass(frozen=True)
class Evidence:
    kind: str  # "image", "caption", "button" or "fact"
    detail: str
    file: str | None = None
    timestamp_s: float | None = None


@dataclass(frozen=True)
class Verdict:
    condition: Condition
    result: str
    reason: str
    evidence: list[Evidence]


def _object(**properties: Any) -> dict[str, Any]:
    """Build a JSON schema for an object in which every field is required."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _list(items: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": items}


TEXT = {"type": "string"}
NUMBER = {"type": "integer"}
OPTIONAL_NUMBER = {"anyOf": [NUMBER, {"type": "null"}]}

# Evidence and reason come before the result, so Claude looks first and decides after.
CHECK_SCHEMA = _object(
    answers=_list(
        _object(
            condition_id=TEXT,
            evidence=_list(
                _object(
                    kind={"type": "string", "enum": ["image", "caption", "button", "fact"]},
                    image_number=OPTIONAL_NUMBER,
                    detail=TEXT,
                )
            ),
            reason=TEXT,
            result={"type": "string", "enum": [MET, NOT_MET, UNCLEAR]},
        )
    )
)

_TAG = _object(detail=TEXT, image_numbers=_list(NUMBER))
TAG_FIELDS = (
    "people", "objects", "setting", "opening", "on_screen_text",
    "headline", "offer", "call_to_action", "product_first_shown",
)  # fmt: skip
TAGS_SCHEMA = _object(
    **{name: _list(_TAG) for name in TAG_FIELDS},
    scenes=_list(_object(detail=TEXT, first_image=NUMBER, last_image=NUMBER)),
)


def _prompt(name: str) -> str:
    return (config.PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


def _numbered(images: Sequence[Image]) -> list[str | Image]:
    """Put a number, and a time for video frames, before each image."""
    content: list[str | Image] = []
    for number, image in enumerate(images, 1):
        time = "" if image.timestamp_s is None else f" (video frame at {image.timestamp_s:.3f} s)"
        content += [f"Image {number}{time}:", image]
    return content


def served_facts(served: Served) -> list[str]:
    """Facts that code can measure better than Claude can see."""
    if served.window is not None:
        window = served.window
        return [
            "The ad has one video.",
            f"The part that played runs from {window.start_s:g} s to {window.end_s:g} s of the original file.",
            f"The played part lasts {window.length_s:g} s.",
            f"The original file lasts {served.file_length_s:g} s.",
        ]
    count = len(served.images)
    if not count:
        return ["The ad has no image and no video. It is text only."]
    facts = ["The ad has one image." if count == 1 else f"The ad is a carousel with {count} cards."]
    if served.crop_top_pct is not None:
        facts.append(f"The image is shown as approved: only the top {served.crop_top_pct}% of its height.")
    return facts


def check_content(
    ad: dict[str, Any], served: Served, conditions: Sequence[Condition], others: Sequence[dict[str, Any]] = ()
) -> Content:
    """Build the message. It names no spend and no results. `others` are ads that compete for the same placement."""
    rivals = [f"<other_caption>\n{item['ad_copy'] or ''}\n</other_caption>" for item in others]
    return [
        *_numbered(served.images),
        "Facts:\n" + "\n".join(f"- {fact}" for fact in served_facts(served)),
        f"<caption>\n{ad['ad_copy'] or ''}\n</caption>\n<button>{ad['cta'] or ''}</button>",
        *(["Captions of the other ads for this placement, only for comparison:\n" + "\n".join(rivals)] if rivals else []),
        "Conditions:\n" + "\n".join(f"[{item.id}] {item.quote}" for item in conditions),
    ]


def _bad(message: str) -> ClaudeError:
    return ClaudeError(BAD_ANSWER, message)


def _squash(text: str) -> str:
    return " ".join(text.split())


def read_verdicts(
    answer: dict[str, Any], ad: dict[str, Any], served: Served, conditions: Sequence[Condition]
) -> list[Verdict]:
    """Check Claude's answer. Every verdict needs evidence that really exists."""
    by_id = {item["condition_id"]: item for item in answer["answers"]}
    if len(by_id) != len(answer["answers"]) or by_id.keys() != {item.id for item in conditions}:
        raise _bad("The answer does not cover each condition exactly once")

    sources = {"caption": ad["ad_copy"], "button": ad["cta"], "fact": "\n".join(served_facts(served))}
    verdicts = []
    for condition in conditions:
        item = by_id[condition.id]
        evidence = []
        for proof in item["evidence"]:
            kind, detail, number = proof["kind"], proof["detail"].strip(), proof["image_number"]
            if not detail:
                raise _bad(f"Condition {condition.id} has empty evidence")
            if kind == "image":
                if number is None or not 1 <= number <= len(served.images):
                    raise _bad(f"Condition {condition.id} cites image {number}, which does not exist")
                image = served.images[number - 1]
                evidence.append(Evidence(kind, detail, image.source, image.timestamp_s))
            else:
                quote = _squash(detail).strip("\"“”")
                if not quote or quote not in _squash(sources[kind] or ""):
                    raise _bad(f"Condition {condition.id} quotes {kind} text that does not exist")
                evidence.append(Evidence(kind, detail))
        if not evidence:
            raise _bad(f"Condition {condition.id} has no evidence")
        verdicts.append(Verdict(condition, item["result"], item["reason"], evidence))
    return verdicts


def check_creative(
    claude: Claude,
    dataset: Path,
    delivery: Delivery,
    conditions: Sequence[Condition],
    record: Recorder,
    crop_top_pct: int | None = None,
    look: int = 1,
    others: Sequence[dict[str, Any]] = (),
) -> list[Verdict]:
    """Judge one ad, exactly as viewers saw it, against each condition.

    An answer with invalid evidence gets one correction, then the error is raised.
    """
    served = served_media(dataset, delivery, crop_top_pct)
    content = list(check_content(delivery.ad, served, conditions, others))
    for attempt in (1, 2):
        try:
            answer = claude.ask(
                f"check creative {delivery.ad['ad_id']}, look {look}",
                _prompt("creative_check"),
                content,
                CHECK_SCHEMA,
                record,
                max_tokens=4_000,
                look=look,
            )
            return read_verdicts(answer, delivery.ad, served, conditions)
        except ClaudeError as error:
            if error.is_temporary or attempt == 2:
                raise
            content.append(f"A check in code rejected an earlier answer: {error}\nGive a complete, corrected answer.")
    raise AssertionError("unreachable")


def passes(verdicts: Sequence[Verdict]) -> bool | None:
    """Return False if any condition fails, None if any is unclear, otherwise True."""
    results = {verdict.result for verdict in verdicts}
    if NOT_MET in results:
        return False
    return None if UNCLEAR in results else True


def read_tags(answer: dict[str, Any], images: Sequence[Image]) -> dict[str, Any]:
    """Replace image numbers with files and times, and refuse numbers that do not exist."""

    def place(number: int) -> dict[str, Any]:
        if not 1 <= number <= len(images):
            raise _bad(f"A tag cites image {number}, which does not exist")
        image = images[number - 1]
        return {"file": image.source, "timestamp_s": image.timestamp_s}

    tags: dict[str, Any] = {}
    for name in TAG_FIELDS:
        for item in answer[name]:
            if not item["detail"].strip() or not item["image_numbers"]:
                raise _bad(f"A tag in {name} has no detail or no image")
        tags[name] = [
            {"detail": item["detail"], "seen_in": [place(number) for number in item["image_numbers"]]}
            for item in answer[name]
        ]
    tags["scenes"] = [
        {"detail": item["detail"], "from": place(item["first_image"]), "to": place(item["last_image"])}
        for item in answer["scenes"]
    ]
    return tags


def describe(claude: Claude, dataset: Path, files: Sequence[str], record: Recorder) -> dict[str, Any]:
    """Describe one file, or all cards of one carousel together."""
    images = [image for file in files for image in file_images(dataset, file)[0]]
    content = [*_numbered(images), "Describe this file."]
    for attempt in (1, 2):
        try:
            prompt = _prompt("creative_tags")
            answer = claude.ask(f"describe {files[0]}", prompt, content, TAGS_SCHEMA, record, max_tokens=10_000)
            return read_tags(answer, images)
        except ClaudeError as error:
            if error.is_temporary or attempt == 2:
                raise
            content.append(f"A check in code rejected an earlier answer: {error}\nGive a complete, corrected answer.")
    raise AssertionError("unreachable")
