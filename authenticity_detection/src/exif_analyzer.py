"""EXIF / metadata analysis.

Important rule: MISSING metadata is NOT evidence of a fake image.
WhatsApp, screenshots, social media and many apps strip EXIF. We only use
metadata as *supporting* evidence and report plain facts + flags.
"""
from PIL import Image

# Tag ids from the EXIF standard
TAG_MAKE, TAG_MODEL, TAG_SOFTWARE, TAG_DATETIME = 271, 272, 305, 306
TAG_EXIF_IFD, TAG_DATETIME_ORIGINAL = 0x8769, 36867

EDITING_SOFTWARE = [
    "photoshop", "gimp", "lightroom", "snapseed", "picsart", "canva", "pixlr",
    "photopea", "affinity", "paint.net", "facetune", "fotor", "polarr", "remini",
]
AI_TOOLS = [
    "stable diffusion", "midjourney", "dall-e", "dalle", "firefly", "comfyui",
    "automatic1111", "novelai", "leonardo", "imagen", "gemini", "openai",
    "generative", "diffusion",
]


# Text that generators / content credentials write into the file (XMP, IPTC, PNG text, C2PA).
# Plain camera photos never contain these.
AI_FILE_MARKERS = [
    b"trainedalgorithmicmedia", b"algorithmicmedia", b"synthid", b"made with google ai",
    b"dall-e", b"midjourney", b"stable diffusion", b"firefly", b"imagen", b"gemini",
    b"google deepmind", b"google ai studio", b"gemini generated", b"imagen 3",
    b"imagen-3", b"made with gemini",
]


def _find_ai_markers(image_path):
    try:
        with open(image_path, "rb") as fh:
            raw = fh.read(30_000_000).lower()
    except Exception:
        return []
    return [m.decode() for m in AI_FILE_MARKERS if m in raw]


def _provenance(image_path):
    """Look inside the raw file for AI labels. Returns (all_markers, declared_ai, ai_edited).
    declared_ai : generator labelled the WHOLE image as AI (IPTC 'trainedAlgorithmicMedia', SynthID)
    ai_edited   : only partly AI ('compositeWithTrainedAlgorithmicMedia', e.g. generative fill)"""
    try:
        with open(image_path, "rb") as fh:
            raw = fh.read(30_000_000).lower()
    except Exception:
        return [], False, False
    markers = [m.decode() for m in AI_FILE_MARKERS if m in raw]
    composite = raw.count(b"compositewithtrainedalgorithmicmedia")
    full = raw.count(b"trainedalgorithmicmedia") - composite
    # Some Gemini exports expose the generator name but omit IPTC's formal
    # trainedAlgorithmicMedia field. Treat that explicit provenance as AI too.
    declared = (
        full > 0
        or b"synthid" in raw
        or b"made with google ai" in raw
        or b"gemini generated" in raw
        or b"made with gemini" in raw
        or b"google ai studio" in raw
        or b"google deepmind" in raw
        or b"imagen 3" in raw
        or b"imagen-3" in raw
    )
    edited = composite > 0 and not declared
    return markers, declared, edited


def _clean(value):
    if value is None:
        return None
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="ignore")
    value = str(value).strip().strip("\x00")
    return value or None


def analyze_exif(image_path: str) -> dict:
    result = {
        "has_exif": False,
        "camera_make": None,
        "camera_model": None,
        "timestamp": None,
        "software": None,
        "camera_info_present": False,
        "editing_software_detected": False,
        "ai_tool_in_metadata": False,
        "ai_declared_in_metadata": False,
        "ai_edited_in_metadata": False,
        "flags": [],
    }
    try:
        img = Image.open(image_path)
        exif = img.getexif()
        info_text = " ".join(f"{k} {v}" for k, v in (img.info or {}).items()
                             if isinstance(v, (str, bytes)))
    except Exception as exc:  # unreadable metadata should never crash the module
        result["flags"].append(f"Could not read metadata: {exc}")
        return result

    if exif and len(exif) > 0:
        result["has_exif"] = True
        result["camera_make"] = _clean(exif.get(TAG_MAKE))
        result["camera_model"] = _clean(exif.get(TAG_MODEL))
        result["software"] = _clean(exif.get(TAG_SOFTWARE))
        ts = _clean(exif.get(TAG_DATETIME))
        try:
            sub = exif.get_ifd(TAG_EXIF_IFD)
            ts = _clean(sub.get(TAG_DATETIME_ORIGINAL)) or ts
        except Exception:
            pass
        result["timestamp"] = ts

    result["camera_info_present"] = bool(result["camera_make"] or result["camera_model"])

    text = f"{result['software'] or ''} {info_text}".lower()
    if any(k in text for k in EDITING_SOFTWARE):
        result["editing_software_detected"] = True
        result["flags"].append("Editing software mentioned in metadata")
    if any(k in text for k in AI_TOOLS):
        result["ai_tool_in_metadata"] = True
        result["flags"].append("AI image tool mentioned in metadata")

    markers, declared, edited = _provenance(image_path)
    if markers:
        result["ai_tool_in_metadata"] = True
        result["ai_declared_in_metadata"] = declared
        result["ai_edited_in_metadata"] = edited
        result["flags"].append("AI-generation marker found inside the file: " + ", ".join(markers))

    if not result["has_exif"]:
        result["flags"].append("No EXIF metadata (common after WhatsApp/screenshots; not suspicious by itself)")
    elif not result["camera_info_present"]:
        result["flags"].append("EXIF present but no camera make/model")
    if result["has_exif"] and not result["timestamp"]:
        result["flags"].append("No capture timestamp in EXIF")
    return result
