"""Copy the per-spot model and sample lots from the local 'park vc' folder into CV_SPOTS_DIR.

    python -m scripts.data_import.import_parking_spots "/Users/alon/Desktop/park vc "

Creates <CV_SPOTS_DIR>/model.p and one lot directory per sample video
(video.mp4 + mask.png + name.txt). data/ is gitignored, so nothing here is committed.
"""

import shutil
import sys
from pathlib import Path

from services.shared.config import settings

LOTS = {
    # key: (video, mask, display name)
    "demo-small": ("parking_crop.mp4", "mask_crop.png", "מגרש הדגמה – 14 חניות"),
    "demo-large": ("parking_1920_1080.mp4", "mask_1920_1080.png", "מגרש הדגמה – 396 חניות"),
}


def main(src: Path) -> None:
    """Copy the per-spot model and the sample lots (video, mask and name) from the local source
    folder into the CV spots folder. A lot whose files are missing is skipped.
    """
    dst = Path(settings.CV_SPOTS_DIR)
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / "model" / "model.p", dst / "model.p")
    for key, (video, mask, name) in LOTS.items():
        if not (src / video).is_file() or not (src / mask).is_file():
            print(f"skip {key}: missing {video} or {mask}")
            continue
        lot = dst / key
        lot.mkdir(exist_ok=True)
        shutil.copy2(src / video, lot / "video.mp4")
        shutil.copy2(src / mask, lot / "mask.png")
        (lot / "name.txt").write_text(name, encoding="utf-8")
        print(f"imported {key} -> {lot}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "/Users/alon/Desktop/park vc "))
