"""Fetch openly-licensed images for the water-leakage classifier (keyless).

Images come from the Openverse API (https://api.openverse.org), which indexes
CC-licensed media (Flickr, Wikimedia, etc.). No API key is required.

Two sets are downloaded:
    raw_positive/  -> leaking / broken pipes, taps, water connections
    raw_negative/  -> water present but NOT a leak (puddles, rainwater, wet
                      pavement, drains). Hard negatives so the model learns
                      "leak" rather than "water" or "street scene".

Usage:
    python fetch_data.py

Then run prepare_dataset.py.
"""

import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import certifi

    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except Exception:  # noqa: BLE001
    SSL_CONTEXT = ssl.create_default_context()

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

USER_AGENT = "CivicTrustAI/1.0 (water-leak dataset research)"

# Leaking / broken water infrastructure.
POSITIVE_QUERIES = [
    "water leak pipe",
    "leaking pipe",
    "burst water pipe",
    "water pipe leak",
    "leaking tap",
    "water tap leak",
    "water main leak",
    "broken pipe water",
    "water leakage",
    "leaking water connection",
    "pipe burst water street",
    "water leak road",
    "faucet leak water",
    "leaking hydrant",
    "water leak",
    "leaking faucet",
    "pipe leak water",
    "broken water main",
    "water leaking wall",
    "leaking valve water",
    "water leak sidewalk",
    "leaking standpipe",
    "gushing water pipe",
    "water leak ground",
    "utility water leak",
    "water leak repair",
]

# Water present but not a leak -> the behaviour the model must NOT flag.
NEGATIVE_QUERIES = [
    "puddle street",
    "rain puddle road",
    "wet pavement rain",
    "rainwater road",
    "water puddle sidewalk",
    "flooded street rain",
    "rain water gutter",
    "street drain water",
    "wet asphalt rain",
    "puddle reflection road",
    "rain water pavement",
    "wet street after rain",
    "rainwater drain grate",
    "puddle parking lot",
    "wet road rain",
    "rain puddle asphalt",
    "water reflection street",
    "puddle grass",
    "rainy street water",
    "water on road surface",
    "rain gutter downspout water",
    "muddy puddle road",
]

PER_QUERY_LIMIT = 60
MIN_DIMENSION = 200
REQUEST_PAUSE = 1.0


def api_get(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60, context=SSL_CONTEXT) as response:
        return json.loads(response.read().decode("utf-8"))


def search(query, limit):
    results = []
    page = 1

    while len(results) < limit:
        params = urllib.parse.urlencode({
            "q": query,
            "page_size": min(20, limit - len(results)),
            "page": page,
            "license_type": "all",
        })
        url = f"https://api.openverse.org/v1/images/?{params}"

        try:
            payload = api_get(url)
        except urllib.error.HTTPError as error:
            print(f"  ! {query!r} page {page} failed: {error}")
            break
        except Exception as error:  # noqa: BLE001
            print(f"  ! {query!r} page {page} error: {error}")
            break

        page_results = payload.get("results", [])
        if not page_results:
            break

        results.extend(page_results)

        if not payload.get("page") or page >= payload.get("page_count", page):
            break

        page += 1
        time.sleep(REQUEST_PAUSE)

    return results


def extension_for(url, fallback=".jpg"):
    suffix = Path(urllib.parse.urlparse(url).path).suffix.lower()
    return suffix if suffix in IMAGE_SUFFIXES else fallback


def download(url, destination):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120, context=SSL_CONTEXT) as response:
        data = response.read()

    if len(data) < 4000:
        raise ValueError("file too small / not an image")

    destination.write_bytes(data)


def collect(queries, output_dir, seen):
    output_dir.mkdir(parents=True, exist_ok=True)
    downloaded = 0

    for query in queries:
        slug = re.sub(r"[^a-z0-9]+", "_", query.lower()).strip("_")
        print(f"\nSearching: {query!r}")

        results = search(query, PER_QUERY_LIMIT)
        kept = 0

        for item in results:
            image_id = item.get("id")
            url = item.get("url")

            if not image_id or not url or image_id in seen:
                continue

            width = item.get("width") or 0
            height = item.get("height") or 0
            if width and height and min(width, height) < MIN_DIMENSION:
                continue

            seen.add(image_id)

            target = output_dir / f"{slug}__{image_id}{extension_for(url)}"

            if target.exists() and target.stat().st_size >= 4000:
                kept += 1
                downloaded += 1
                continue

            try:
                download(url, target)
            except Exception as error:  # noqa: BLE001
                print(f"  - skip {image_id}: {error}")
                continue

            kept += 1
            downloaded += 1

        print(f"  kept {kept} images")

    return downloaded


def main():
    seen = set()

    positives = collect(POSITIVE_QUERIES, Path("raw_positive"), seen)
    negatives = collect(NEGATIVE_QUERIES, Path("raw_negative"), seen)

    print(f"\nCollected {positives} positive (leak) images -> raw_positive/")
    print(f"Collected {negatives} negative (no-leak water) images -> raw_negative/")


if __name__ == "__main__":
    main()
