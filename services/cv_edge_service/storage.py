"""Uploaded demo videos on local disk, one JSON sidecar per video."""

import asyncio
import json
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

from fastapi import UploadFile

from services.cv_edge_service.video import VideoError, probe
from services.shared.errors import NOT_FOUND, VALIDATION, AppError

ALLOWED_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
SAMPLE_ID = "sample"
CHUNK = 1024 * 1024


@dataclass(frozen=True)
class StoredVideo:
    """A stored video: id, file name, owner (None for the bundled sample, visible to every host),
    size, duration and creation time.
    """

    id: str
    filename: str
    owner_id: str | None  # None: the bundled sample, visible to every host
    size_bytes: int
    duration_s: float
    created_at: str


class VideoStore:
    """Stores the uploaded videos on disk, with a metadata file for each, and lists them per owner."""

    def __init__(self, root: Path, *, max_bytes: int, sample: Path | None = None) -> None:
        """Set the storage folder, the maximum upload size and the optional sample video."""
        self.root = root
        self.max_bytes = max_bytes
        self.sample = sample

    def _sample(self) -> StoredVideo | None:
        """The bundled sample video as a StoredVideo, or None when it does not exist."""
        if self.sample is None or not self.sample.is_file():
            return None
        return _sample_video(self.sample, self.sample.stat().st_mtime)

    async def save(self, upload: UploadFile, owner_id: str) -> StoredVideo:
        """Save an uploaded video in chunks. Only allowed file types are accepted, and a file above
        the maximum size is refused (413) and removed.
        """
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            raise AppError(VALIDATION, "Unsupported video type", 422)
        self.root.mkdir(parents=True, exist_ok=True)
        video_id = uuid.uuid4().hex
        path = self.root / f"{video_id}{suffix}"
        size = 0
        try:
            with path.open("wb") as out:
                while chunk := await upload.read(CHUNK):
                    size += len(chunk)
                    if size > self.max_bytes:
                        raise AppError("TOO_LARGE", "Video is too large", 413)
                    out.write(chunk)
            info = await asyncio.to_thread(probe, path)
        except VideoError as exc:
            path.unlink(missing_ok=True)
            raise AppError(VALIDATION, "File is not a readable video", 422) from exc
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        video = StoredVideo(
            id=video_id,
            filename=Path(upload.filename or path.name).name,
            owner_id=owner_id,
            size_bytes=size,
            duration_s=round(info.frame_count / info.fps, 1),
            created_at=datetime.now(UTC).isoformat(),
        )
        (self.root / f"{video_id}.json").write_text(json.dumps(asdict(video) | {"path": path.name}))
        return video

    def _load(self, video_id: str) -> tuple[StoredVideo, Path] | None:
        """Load a stored video and its path by id, or None when the id is invalid or unknown."""
        if not video_id.isalnum():
            return None
        meta = self.root / f"{video_id}.json"
        if not meta.is_file():
            return None
        data = json.loads(meta.read_text())
        path = self.root / data.pop("path")
        return StoredVideo(**data), path

    def list(self, owner_id: str) -> list[StoredVideo]:
        """The videos a host may use: the sample and the host's own uploads."""
        videos = [s] if (s := self._sample()) else []
        if self.root.is_dir():
            for meta in sorted(self.root.glob("*.json")):
                loaded = self._load(meta.stem)
                if loaded and loaded[0].owner_id == owner_id:
                    videos.append(loaded[0])
        return videos

    def get(self, video_id: str, owner_id: str) -> tuple[StoredVideo, Path]:
        """The video and its file, if ``owner_id`` may use it (own uploads and the sample)."""
        if video_id == SAMPLE_ID:
            sample = self._sample()
            if sample is not None and self.sample is not None:
                return sample, self.sample
        else:
            loaded = self._load(video_id)
            if loaded and loaded[0].owner_id == owner_id and loaded[1].is_file():
                return loaded
        raise AppError(NOT_FOUND, "Video not found", 404)


@cache
def _sample_video(path: Path, _mtime: float) -> StoredVideo | None:
    """Describe the sample video (size and duration); None if it cannot be read."""
    try:
        info = probe(path)
    except VideoError:
        return None
    return StoredVideo(
        id=SAMPLE_ID,
        filename=path.name,
        owner_id=None,
        size_bytes=path.stat().st_size,
        duration_s=round(info.frame_count / info.fps, 1),
        created_at="",
    )
