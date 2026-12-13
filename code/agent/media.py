"""Prepares the images Claude looks at: photos, carousel cards and video frames.

Claude must judge what viewers saw, so a video is limited to the part that played,
and an approved crop is applied before anything is shown.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from functools import lru_cache
from math import floor
from pathlib import Path

from . import config
from .claude import Image
from .data import DatasetError, Delivery, media_files
from .pricing import image_tokens

FRAME_STEP_S = 0.5
FRAMES_PER_RUN = 40  # ffmpeg fails when asked for too many single frames at once
END_TOLERANCE_S = 0.05
WINDOW_WORDING = "playback window"


_EXTRACTING = threading.Lock()  # two cases may need the same frames at the same time


class MediaError(DatasetError):
    """A media file cannot be read or prepared."""


@dataclass(frozen=True)
class Window:
    """The part of a video that played, in seconds from the start of the original file."""

    start_s: float
    end_s: float

    @property
    def length_s(self) -> float:
        return round(self.end_s - self.start_s, 3)


@dataclass(frozen=True)
class Served:
    """What one delivery showed, ready for Claude. Text-only ads have no images."""

    images: list[Image]
    window: Window | None = None  # only for videos
    file_length_s: float | None = None
    crop_top_pct: int | None = None


def _run(*command: str | Path) -> str:
    if shutil.which(str(command[0])) is None:
        raise MediaError(f"{command[0]} is not installed. See README.md.")
    done = subprocess.run([str(part) for part in command], capture_output=True, text=True)
    if done.returncode:
        raise MediaError(f"{command[0]} failed: {done.stderr.strip()[-300:]}")
    return done.stdout


def is_video(file: str) -> bool:
    return file.lower().endswith(".mp4")


@lru_cache(maxsize=None)
def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=None)
def _frame_times(path: Path) -> tuple[float, ...]:
    """Return the exact time of every frame in a video."""
    out = _run(
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "frame=best_effort_timestamp_time", "-of", "json", path,
    )  # fmt: skip
    times = tuple(float(frame["best_effort_timestamp_time"]) for frame in json.loads(out)["frames"])
    if not times or list(times) != sorted(times):
        raise MediaError(f"Cannot read the frame times of {path.name}")
    return times


@lru_cache(maxsize=None)
def video_length(path: Path) -> float:
    return float(_run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path))


def served_window(delivery: Delivery, length_s: float) -> Window:
    """Return the part of the video that played.

    Segments describe the played cut only if the test record says so, or if they cover
    the whole file. Other segments only measure the first seconds of a full video.
    """
    if delivery.segments:
        start = min(row["segment_start_ms"] for row in delivery.segments) / 1000
        end = max(row["segment_end_ms"] for row in delivery.segments) / 1000
        if any(WINDOW_WORDING in row["changed_element"] for row in delivery.tests):
            if end > length_s + END_TOLERANCE_S:
                raise MediaError(f"{delivery.id} played past the end of its video")
            return Window(start, end)
    return Window(0.0, length_s)


def pick_frames(times: tuple[float, ...], window: Window, step_s: float = FRAME_STEP_S) -> list[int]:
    """Choose a frame every `step_s` seconds, plus the last one, all inside the window."""
    inside = [number for number, time in enumerate(times) if window.start_s <= time < window.end_s]
    if not inside:
        raise MediaError("No video frame falls inside the playback window")
    picked = []
    target = window.start_s
    for number in inside:
        if times[number] >= target:
            picked.append(number)
            while target <= times[number]:
                target += step_s
    if picked[-1] != inside[-1]:
        picked.append(inside[-1])
    return picked


def _extract(path: Path, numbers: list[int]) -> list[Path]:
    """Save the chosen frames once, then reuse them."""
    folder = config.FRAMES_DIR / file_hash(path)[:16]
    with _EXTRACTING:
        missing = [number for number in numbers if not (folder / f"{number:05}.jpg").is_file()]
        folder.mkdir(parents=True, exist_ok=True)
        for start in range(0, len(missing), FRAMES_PER_RUN):
            _extract_group(path, missing[start : start + FRAMES_PER_RUN], folder)
    return [folder / f"{number:05}.jpg" for number in numbers]


def _extract_group(path: Path, numbers: list[int], folder: Path) -> None:
    with tempfile.TemporaryDirectory(dir=folder) as temporary:
        chosen = "+".join(f"eq(n,{number})" for number in numbers)
        _run(
            "ffmpeg", "-v", "error", "-i", path, "-vf", f"select='{chosen}'",
            "-fps_mode", "passthrough", "-q:v", "2", Path(temporary) / "%05d.jpg",
        )  # fmt: skip
        made = sorted(Path(temporary).glob("*.jpg"))
        if len(made) != len(numbers):
            raise MediaError(f"Got {len(made)} of {len(numbers)} frames from {path.name}")
        for number, file in zip(numbers, made):
            file.replace(folder / f"{number:05}.jpg")


def video_frames(path: Path, name: str, window: Window, step_s: float = FRAME_STEP_S) -> list[Image]:
    times = _frame_times(path)
    numbers = pick_frames(times, window, step_s)
    frames = [file.read_bytes() for file in _extract(path, numbers)]
    tokens = image_tokens(*image_size(frames[0]))  # all frames of a video have the same size
    return [
        Image(frame, "image/jpeg", name, round(times[number], 3), tokens) for number, frame in zip(numbers, frames)
    ]


def image_size(data: bytes) -> tuple[int, int]:
    """Return the width and height of an image."""
    with tempfile.NamedTemporaryFile(suffix=".img") as file:
        file.write(data)
        file.flush()
        out = _run("ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", file.name)
    width, height = out.strip().split(",")[:2]
    return int(width), int(height)


def crop_top(image: Image, percent: int) -> Image:
    """Keep only the top part of an image."""
    if not 0 < percent < 100:
        raise MediaError(f"Invalid crop: {percent}%")
    width, height = image_size(image.data)
    kept = floor(height * percent / 100)
    with tempfile.TemporaryDirectory() as temporary:
        source, target = Path(temporary) / "in.jpg", Path(temporary) / "out.jpg"
        source.write_bytes(image.data)
        _run("ffmpeg", "-v", "error", "-i", source, "-vf", f"crop={width}:{kept}:0:0:exact=1", "-q:v", "2", target)
        return Image(
            target.read_bytes(), "image/jpeg", f"{image.source} (top {percent}%)", tokens=image_tokens(width, kept)
        )


def file_images(dataset: Path, file: str) -> tuple[list[Image], float | None]:
    """Return a whole file as images, and its length if it is a video."""
    path = dataset / file
    if not path.is_file():
        raise MediaError(f"Missing media file: {file}")
    if is_video(file):
        length = video_length(path)
        return video_frames(path, file, Window(0.0, length)), length
    data = path.read_bytes()
    return [Image(data, "image/jpeg", file, tokens=image_tokens(*image_size(data)))], None


def served_media(
    dataset: Path, delivery: Delivery, crop_top_pct: int | None = None, step_s: float = FRAME_STEP_S
) -> Served:
    """Return exactly what viewers of this delivery saw, with an approved crop if there is one."""
    files = media_files(delivery.ad)
    videos = [file for file in files if is_video(file)]
    if videos:
        if len(files) > 1:
            raise MediaError(f"{delivery.ad['ad_id']} mixes a video with other files")
        if crop_top_pct is not None:
            raise MediaError("Cropping a video is not supported")
        path = dataset / videos[0]
        length = video_length(path)
        window = served_window(delivery, length)
        return Served(video_frames(path, videos[0], window, step_s), window, length)
    images = [image for file in files for image in file_images(dataset, file)[0]]
    if crop_top_pct is not None:
        images = [crop_top(image, crop_top_pct) for image in images]
    return Served(images, crop_top_pct=crop_top_pct)
