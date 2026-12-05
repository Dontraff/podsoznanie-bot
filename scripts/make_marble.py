"""Делает фон карты из макета: убирает надписи и рамку, оставляя мрамор.

python -m scripts.make_marble <путь к макету карты>
Нужны pillow и opencv-python-headless (только для этого скрипта).
"""
import sys
from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).resolve().parent.parent / "webapp" / "src" / "assets" / "marble.jpg"

# прямоугольники с надписями на макете 1024×640
TEXT_BOXES = [
    (50, 30, 510, 170),    # логотип
    (750, 45, 1000, 140),  # бейдж уровня
    (40, 410, 460, 580),   # владелец, имя, номер
    (795, 425, 990, 580),  # процент кэшбэка
]
CROP = 12  # отрезаем золотую рамку по краю


def main(src_path: str) -> None:
    img = cv2.imdecode(np.fromfile(src_path, dtype=np.uint8), cv2.IMREAD_COLOR)
    img = cv2.resize(img, (1024, 640), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    mask = np.zeros(gray.shape, np.uint8)
    for x1, y1, x2, y2 in TEXT_BOXES:
        roi = gray[y1:y2, x1:x2]
        mask[y1:y2, x1:x2] = np.where(roi > 34, 255, 0).astype(np.uint8)
    mask = cv2.dilate(mask, np.ones((7, 7), np.uint8), iterations=2)

    clean = cv2.inpaint(img, mask, 12, cv2.INPAINT_TELEA)
    h, w = clean.shape[:2]
    clean = clean[CROP:h - CROP, CROP:w - CROP]

    # уголки рамки со скруглением
    ch, cw = clean.shape[:2]
    corner = np.zeros((ch, cw), np.uint8)
    r = 34
    for cx, cy in [(0, 0), (cw - r, 0), (0, ch - r), (cw - r, ch - r)]:
        sub = cv2.cvtColor(clean[cy:cy + r, cx:cx + r], cv2.COLOR_BGR2GRAY)
        corner[cy:cy + r, cx:cx + r] = np.where(sub > 30, 255, 0).astype(np.uint8)
    corner = cv2.dilate(corner, np.ones((5, 5), np.uint8))
    clean = cv2.inpaint(clean, corner, 8, cv2.INPAINT_TELEA)

    clean = cv2.resize(clean, (1024, 646), interpolation=cv2.INTER_CUBIC)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".jpg", clean, [cv2.IMWRITE_JPEG_QUALITY, 88, cv2.IMWRITE_JPEG_PROGRESSIVE, 1])
    assert ok
    OUT.write_bytes(buf.tobytes())
    print("saved", OUT, clean.shape)


if __name__ == "__main__":
    main(sys.argv[1])
