"""Train a per-lot empty/occupied classifier from one video of that lot.

    python -m scripts.ml.train_parking_spots data/parking_spots/real-lot

The lot directory needs:
  video.mp4    recording of the lot (a whole-lot view, e.g. drone or high mast)
  mask.png     one white rectangle per parking space, same size as the video
  ref.png      the frame the mask was drawn on (used to undo camera drift)
  labels.json  [0/1, ...] per space in mask order (top-to-bottom, left-to-right), 1 = occupied,
               valid for the reference frame; spaces whose state changes during the clip add a
               little label noise.

Writes <lot>/model.p (an SVC with a ``crop_size`` attribute) and prints a held-out
evaluation on the last third of the video (frames never used for training).
"""

import json
import pickle
import sys
from pathlib import Path

import cv2
import numpy as np
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.svm import SVC

from services.cv_edge_service.spots import Stabilizer, spots_from_mask

CROP = (12, 24)  # w, h: stalls are about twice as long as wide
STEP_S = 0.5
JITTER = [(0, 0), (2, 0), (-2, 0), (0, 2), (0, -2)]
MAX_TRAIN = 15000


def build(lot: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build the training data from one lot folder. For every sampled frame (every 0.5 s,
    stabilized to the reference frame) it cuts the crop of each parking space, also shifted by a
    few pixels (jitter), resizes it to 12 by 24, and labels it with the space's value from
    labels.json. Returns the crops, the labels and the video time of each crop.
    """
    cap = cv2.VideoCapture(str(lot / "video.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    spots = spots_from_mask(cv2.imread(str(lot / "mask.png"), cv2.IMREAD_GRAYSCALE))
    labels = json.loads((lot / "labels.json").read_text())
    if len(labels) != len(spots):
        raise SystemExit(f"labels.json has {len(labels)} entries, mask has {len(spots)} spaces")
    stab = Stabilizer(cv2.imread(str(lot / "ref.png")))
    xs, ys, ts = [], [], []
    for fi in range(0, n, max(1, round(fps * STEP_S))):
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, frame = cap.read()
        if not ok:
            break
        frame = stab(frame)
        for s, label in zip(spots, labels, strict=True):
            for dx, dy in JITTER:
                crop = frame[s.y + dy : s.y + dy + s.h, s.x + dx : s.x + dx + s.w]
                if crop.shape[:2] != (s.h, s.w):
                    continue
                xs.append(cv2.resize(crop, CROP, interpolation=cv2.INTER_AREA).ravel() / 255.0)
                ys.append(label)
                ts.append(fi / fps)
    return np.asarray(xs, np.float32), np.asarray(ys), np.asarray(ts)


def main(lot: Path) -> None:
    """Train and evaluate the classifier for one lot: the first two thirds of the video (by time)
    are used for training and the last third is held out to test it. It trains an RBF-kernel
    SVC, prints the confusion matrix and the classification report, and saves the model as
    model.p with its crop size.
    """
    x, y, t = build(lot)
    split = t.max() * 2 / 3
    train, test = np.where(t < split)[0], np.where(t >= split)[0]
    rng = np.random.default_rng(0)
    if len(train) > MAX_TRAIN:
        train = rng.choice(train, MAX_TRAIN, replace=False)
    model = SVC(C=10, gamma="scale").fit(x[train], y[train])
    pred = model.predict(x[test])
    print(confusion_matrix(y[test], pred))
    print(classification_report(y[test], pred, target_names=["empty", "occupied"], digits=3))
    model.crop_size = CROP
    with (lot / "model.p").open("wb") as fh:
        pickle.dump(model, fh)
    print(f"saved {lot / 'model.p'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
