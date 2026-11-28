import os
import sys
import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from predict import analyze_image
from src.exif_analyzer import analyze_exif
from src.fusion import fuse, LIKELY_GENUINE, LIKELY_AI, POSSIBLE_MANIP, UNCERTAIN

VERDICTS = {LIKELY_GENUINE, LIKELY_AI, POSSIBLE_MANIP, UNCERTAIN}


def _photo(tmp_path, name="a.jpg", size=(400, 300), quality=90):
    rng = np.random.default_rng(0)
    arr = rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8)
    p = tmp_path / name
    Image.fromarray(arr).save(p, quality=quality)
    return str(p)


def _exif(cam=False, edit=False, ai_tool=False, has=True, gen=False):
    return {"has_exif": has, "generator_like_size": gen, "camera_info_present": cam, "editing_software_detected": edit,
            "ai_tool_in_metadata": ai_tool, "flags": []}


def test_structure_and_valid_verdict(tmp_path):
    r = analyze_image(_photo(tmp_path))
    assert r["verdict"] in VERDICTS
    for key in ("ai_generated", "manipulation", "exif", "reasons", "confidence", "needs_manual_review"):
        assert key in r


def test_corrupt_file_goes_to_manual_review(tmp_path):
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"not an image")
    r = analyze_image(str(bad))
    assert r["verdict"] == UNCERTAIN and r["needs_manual_review"]


def test_missing_exif_is_not_fake(tmp_path):
    ex = analyze_exif(_photo(tmp_path))
    assert ex["has_exif"] is False and ex["editing_software_detected"] is False


def test_resize_and_compression_not_flagged(tmp_path):
    p = _photo(tmp_path, size=(1600, 1200))
    small = tmp_path / "small.jpg"
    Image.open(p).resize((640, 480)).save(small, quality=60)
    assert analyze_image(str(small))["verdict"] != POSSIBLE_MANIP


def test_fusion_conflict_is_uncertain():
    ai, mp = {"score": 0.97}, {"score": 0.1}
    assert fuse(ai, mp, _exif(cam=True))["verdict"] == UNCERTAIN


def test_fusion_ai_with_generator_size():
    assert fuse({"score": 0.97}, {"score": 0.1}, _exif(has=False, gen=True))["verdict"] == LIKELY_AI


def test_fusion_ai_score_alone_is_not_enough():
    # normal photo size, no metadata: AI score alone must go to manual review
    assert fuse({"score": 1.0}, {"score": 0.1}, _exif(has=False, gen=False))["verdict"] == UNCERTAIN


def test_fusion_genuine():
    assert fuse({"score": 0.05}, {"score": 0.1}, _exif(cam=True))["verdict"] == LIKELY_GENUINE


def test_fusion_manipulation():
    assert fuse({"score": 0.1}, {"score": 0.9}, _exif(edit=True))["verdict"] == POSSIBLE_MANIP


def test_fusion_no_ai_weights_never_genuine():
    assert fuse({"score": None}, {"score": 0.1}, _exif(cam=True))["verdict"] == UNCERTAIN


def test_prepare_image_shrinks():
    from PIL import Image as PILImage
    from src.ai_detector import prepare_image
    big = PILImage.new("RGB", (1080, 1920), "red")
    assert prepare_image(big, 32).size == (32, 32)
    assert prepare_image(big, None).size == (1080, 1920)


def test_fusion_generator_size_without_camera_not_genuine():
    assert fuse({"score": 0.05}, {"score": 0.1}, _exif(has=False, gen=True))["verdict"] == UNCERTAIN


def test_split_indices_balanced_and_disjoint():
    from src.splits import split_indices
    labels = [0] * 100 + [1] * 100
    tr, va, te = split_indices(labels, max_per_class=50)
    assert len(tr) == 80 and len(va) == 10 and len(te) == 10
    assert not (set(tr) & set(va)) and not (set(tr) & set(te)) and not (set(va) & set(te))
    assert sum(labels[i] for i in tr) == 40   # half of the training set is class 1


def test_ai_marker_in_file_is_detected(tmp_path):
    from PIL.PngImagePlugin import PngInfo
    meta = PngInfo()
    meta.add_text("XML:com.adobe.xmp", "<x>DigitalSourceType trainedAlgorithmicMedia</x>")
    p = tmp_path / "gen.png"
    Image.new("RGB", (64, 64), "blue").save(p, pnginfo=meta)
    ex = analyze_exif(str(p))
    assert ex["ai_tool_in_metadata"] is True


def test_plain_image_has_no_ai_marker(tmp_path):
    assert analyze_exif(_photo(tmp_path))["ai_tool_in_metadata"] is False


def test_no_camera_data_never_genuine():
    assert fuse({"score": 0.02}, {"score": 0.1}, _exif(cam=False, has=False))["verdict"] == UNCERTAIN


def test_declared_ai_label_wins_over_low_pixel_score():
    ex = _exif(has=False)
    ex["ai_declared_in_metadata"] = True
    assert fuse({"score": 0.05}, {"score": 0.1}, ex)["verdict"] == LIKELY_AI


def test_ai_edited_label_is_possible_manipulation():
    ex = _exif(cam=True)
    ex["ai_edited_in_metadata"] = True
    assert fuse({"score": 0.05}, {"score": 0.1}, ex)["verdict"] == POSSIBLE_MANIP


def test_composite_marker_is_edited_not_declared(tmp_path):
    from PIL.PngImagePlugin import PngInfo
    meta = PngInfo()
    meta.add_text("XML:com.adobe.xmp", "<x>compositeWithTrainedAlgorithmicMedia</x>")
    p = tmp_path / "edit.png"
    Image.new("RGB", (64, 64), "green").save(p, pnginfo=meta)
    ex = analyze_exif(str(p))
    assert ex["ai_edited_in_metadata"] is True and ex["ai_declared_in_metadata"] is False


def test_full_ai_marker_is_declared(tmp_path):
    from PIL.PngImagePlugin import PngInfo
    meta = PngInfo()
    meta.add_text("XML:com.adobe.xmp", "<x>trainedAlgorithmicMedia</x>")
    p = tmp_path / "gen2.png"
    Image.new("RGB", (64, 64), "red").save(p, pnginfo=meta)
    assert analyze_exif(str(p))["ai_declared_in_metadata"] is True
