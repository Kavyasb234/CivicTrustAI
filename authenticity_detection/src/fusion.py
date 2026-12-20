"""Combine the three signals into one of four final outcomes.

No single signal decides alone. Thresholds are at the top so they are easy to
tune after you look at the confusion matrix.
"""
LIKELY_GENUINE = "Likely Genuine"
LIKELY_AI = "Likely AI-Generated"
POSSIBLE_MANIP = "Possible Manipulation"
UNCERTAIN = "Uncertain / Manual Review"

AI_HIGH = 0.85        # strong AI signal
AI_VERY_HIGH = 0.95   # strong enough to call AI even without a second signal
AI_LOW = 0.30         # clearly not AI
AI_LOW_WITH_CAMERA = 0.45
MANIP_HIGH = 0.60
MANIP_MID = 0.50
MANIP_LOW = 0.35


def fuse(ai: dict, manip: dict, exif: dict) -> dict:
    ai_s = ai.get("score")            # may be None if weights are missing
    mp_s = manip["score"]
    cam = exif["camera_info_present"]
    edit = exif["editing_software_detected"]
    ai_tool = exif["ai_tool_in_metadata"]
    reasons = []

    def out(verdict, confidence):
        return {"verdict": verdict, "confidence": confidence,
                "needs_manual_review": verdict == UNCERTAIN, "reasons": reasons}

    # 0. The file itself carries an AI label written by the generator (IPTC / SynthID).
    #    This is stronger than any pixel score, so it decides even if the pixel detector is low.
    if exif.get("ai_declared_in_metadata"):
        reasons.append("The file's own metadata labels it as AI-generated (IPTC AI label / SynthID).")
        if ai_s is not None:
            reasons.append(f"Pixel detector score is {ai_s:.2f} (it can miss newer generators).")
        return out(LIKELY_AI, "high")
    if exif.get("ai_edited_in_metadata"):
        reasons.append("The file's metadata says part of the image was edited with AI tools.")
        return out(POSSIBLE_MANIP, "medium")

    # 1. Explicit generator provenance in metadata is stronger than the pixel
    # classifier. New generators such as Gemini can score very low in that model.
    if ai_tool:
        reasons.append("Metadata mentions an AI image generator.")
        if ai_s is not None:
            reasons.append(f"AI detector score {ai_s:.2f}.")
        return out(LIKELY_AI, "high" if ai_s is not None and ai_s >= AI_HIGH else "medium")

    # The current pixel model is known to over-score some genuine phone photos.
    # Camera make/model plus clean manipulation signals are stronger provenance
    # evidence than a conflicting pixel-only score.
    if ai_s is not None and ai_s >= AI_HIGH and cam and mp_s < MANIP_HIGH and not edit:
        reasons.append(f"Pixel detector score is high ({ai_s:.2f}), but camera metadata is present and manipulation evidence is low.")
        reasons.append("Camera provenance takes priority over the known false-positive-prone pixel score.")
        return out(LIKELY_GENUINE, "medium")

    # Report an edit signal before considering the less reliable AI pixel score.
    # The detector's public label begins at 0.60; align fusion with that threshold.
    if mp_s >= MANIP_HIGH or (edit and mp_s >= MANIP_MID):
        reasons.append(f"Manipulation score is {mp_s:.2f} (uneven compression/error levels).")
        if edit:
            reasons.append("Editing software mentioned in metadata.")
        return out(POSSIBLE_MANIP, "high" if (mp_s >= MANIP_HIGH and edit) else "medium")

    # 2. AI detector strongly positive. The AI score ALONE is not enough: the model was
    #    trained on small CIFAKE images, so it can be over-confident on large phone photos.
    #    We need a second sign (generator-like image size) before calling it AI.
    if ai_s is not None and ai_s >= AI_HIGH:
        reasons.append(f"AI detector score is high ({ai_s:.2f}).")
        if cam:
            reasons.append("But real camera metadata is present, so signals conflict.")
            return out(UNCERTAIN, "low")
        if not exif["has_exif"]:
            reasons.append("No metadata (not suspicious alone, but gives no camera evidence).")
        if exif.get("generator_like_size") and (ai_s >= AI_VERY_HIGH or mp_s < MANIP_MID):
            reasons.append("Image size is typical for AI generators (width and height multiples of 64).")
            return out(LIKELY_AI, "high" if ai_s >= AI_VERY_HIGH else "medium")
        reasons.append("No second sign supports the AI score (size looks like a normal photo), "
                       "so a person should check this image.")
        return out(UNCERTAIN, "low")

    # Genuine needs positive evidence. Missing metadata alone is not proof of fabrication,
    #    because the AI detector can miss images from newer generators.
    if ai_s is not None and mp_s < MANIP_LOW and not edit and cam and ai_s <= AI_LOW_WITH_CAMERA:
        reasons.append(f"AI score low ({ai_s:.2f}) and manipulation score low ({mp_s:.2f}).")
        reasons.append("Camera make/model present in metadata.")
        return out(LIKELY_GENUINE, "high" if ai_s <= AI_LOW else "medium")

    # 5. Everything else
    if ai_s is None:
        reasons.append("AI detector not available, so no complete decision was possible.")
    if not cam:
        reasons.append("No camera metadata, so the image cannot be confirmed as genuine.")
    if edit:
        reasons.append("Editing software mentioned in metadata, but pixel evidence is weak.")
    reasons.append("Signals are weak or mixed; a human should check this image.")
    return out(UNCERTAIN, "low")
