import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from image_comparison import compare_images, load_image


def make_red(path):
    Image.new("RGB", (200, 200), "red").save(path)


def make_noise(path):
    rng = np.random.default_rng(0)
    data = rng.integers(0, 256, (200, 200, 3), dtype=np.uint8)
    Image.fromarray(data).save(path)


def test_load_image(tmp_path):
    path = tmp_path / "red.png"
    make_red(path)
    assert load_image(path).size == (200, 200)


def test_identical_images(tmp_path):
    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    make_red(a)
    make_red(b)
    result = compare_images(a, b)
    assert result["phash_distance"] == 0
    assert result["ssim"] > 0.99


def test_different_images(tmp_path):
    a = tmp_path / "a.png"
    c = tmp_path / "c.png"
    make_red(a)
    make_noise(c)
    result = compare_images(a, c)
    assert result["ssim"] < 0.5
    assert "different" in result["verdict"].lower()


def test_always_needs_human_review(tmp_path):
    a = tmp_path / "a.png"
    make_red(a)
    assert compare_images(a, a)["needs_human_review"] is True


def test_missing_file():
    with pytest.raises(FileNotFoundError):
        load_image("no_such_image.png")