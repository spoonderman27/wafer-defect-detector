import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def make_disc(h=30, w=30):
    y, x = np.mgrid[:h, :w]
    inside = ((y + 0.5) / h * 2 - 1) ** 2 + ((x + 0.5) / w * 2 - 1) ** 2 <= 1
    return inside.astype(np.uint8)


@pytest.fixture
def disc():
    return make_disc()
