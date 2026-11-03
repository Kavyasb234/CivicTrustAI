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

def make_scene(path, size=(200, 200)):
    width, height = size
    row = np.linspace(0, 255, width).astype(np.uint8)
    gray = np.tile(row, (height, 1))
    scene = np.stack([gray, gray, gray], axis=2)
    scene[height // 4: height // 2, width // 4: width // 2] = [200, 30, 30]
    scene[height // 2: 3 * height // 4, width // 2: 3 * width // 4] = [30, 30, 200]
    Image.fromarray(scene).save(path)


def test_different_dimensions(tmp_path):
    small = tmp_path / "small.png"
    large = tmp_path / "large.png"
    make_scene(small, (200, 200))
    make_scene(large, (400, 300))
    result = compare_images(small, large)
    assert result["ssim"] > 0.9
    assert result["phash_distance"] <= 10


def test_slightly_modified_image(tmp_path):
    original = tmp_path / "original.png"
    modified = tmp_path / "modified.png"
    make_scene(original)
    scene = np.array(Image.open(original)).astype(int)
    scene = np.clip(scene + 8, 0, 255).astype(np.uint8)
    scene[10:20, 10:20] = 0
    Image.fromarray(scene).save(modified)
    result = compare_images(original, modified)
    assert 0.5 < result["ssim"] < 1.0
    assert result["phash_distance"] <= 20


def test_missing_image_during_comparison(tmp_path):
    real = tmp_path / "real.png"
    make_scene(real)
    missing = tmp_path / "missing.png"
    with pytest.raises(FileNotFoundError):
        compare_images(real, missing)
    with pytest.raises(FileNotFoundError):
        compare_images(missing, real)