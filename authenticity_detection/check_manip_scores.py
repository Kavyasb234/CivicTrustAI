"""Print manipulation scores for every image in a folder (to choose a good threshold).

Usage:  python check_manip_scores.py test_images/real
        python check_manip_scores.py test_images/edited
"""
import os
import sys
from src.manipulation import detect_manipulation

folder = sys.argv[1]
print(f"{'file':40} {'manip_score':>11}")
for name in sorted(os.listdir(folder)):
    if name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        print(f"{name[:40]:40} {detect_manipulation(os.path.join(folder, name))['score']:>11}")
