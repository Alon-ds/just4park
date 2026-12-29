"""Download the gate-camera demo clip to settings.CV_SAMPLE_VIDEO.

The clip is Intel's ``car-detection.mp4`` (cars on a road, about 30 s, ~3 MB) from
https://github.com/intel-iot-devkit/sample-videos, licensed CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/). It is downloaded rather than committed.

    python -m scripts.data_import.fetch_cv_sample [--force]
"""

import argparse
import sys
import urllib.request
from pathlib import Path

from services.shared.config import settings

# Use a fixed upstream commit so tests do not silently change when master moves.
SAMPLE_BASE_URL = "https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/57978890822836f2b4743852f04f62fc511757e4"
SAMPLE_URL = f"{SAMPLE_BASE_URL}/car-detection.mp4"
ATTRIBUTION = (
    "car-detection.mp4 by Intel IoT DevKit (github.com/intel-iot-devkit/sample-videos), "
    "CC BY 4.0. Used unmodified as the Just4Park gate-camera demo clip.\n"
)
MIN_BYTES = 100_000  # a Git LFS pointer or an error page is much smaller


def fetch(dest: Path, *, force: bool = False) -> Path:
    """Download the demo gate-camera video to the given path (to a temporary file first, then
    moved) and write its attribution file. Skips the download when a valid file is already
    there, unless forced. A file that is too small is refused.
    """
    if dest.is_file() and dest.stat().st_size >= MIN_BYTES and not force:
        print(f"sample already at {dest}")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(SAMPLE_URL, timeout=60) as resp, tmp.open("wb") as out:
        while chunk := resp.read(1 << 16):
            out.write(chunk)
    if tmp.stat().st_size < MIN_BYTES:
        tmp.unlink()
        raise RuntimeError("download is too small to be the sample video")
    tmp.replace(dest)
    dest.with_name("ATTRIBUTION.txt").write_text(ATTRIBUTION)
    print(f"saved {dest} ({dest.stat().st_size // 1024} KB)")
    return dest


def main() -> int:
    """Command-line entry: download the sample video to the configured path (`--force` downloads
    again).
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="download even if present")
    args = parser.parse_args()
    fetch(Path(settings.CV_SAMPLE_VIDEO), force=args.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
