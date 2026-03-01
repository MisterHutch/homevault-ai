import os
import json
import base64
import urllib.request
import urllib.parse
import anthropic
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
GOOGLE_GEOCODING_KEY = os.environ.get("GOOGLE_GEOCODING_KEY")

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)


def get_exif_gps(image_path: str):
    """Extract (lat, lon) from EXIF. Returns None if not found."""
    try:
        img = Image.open(image_path)
        exif_data = img._getexif()
        if not exif_data:
            return None
        gps_info = {}
        for tag_id, value in exif_data.items():
            tag = TAGS.get(tag_id, tag_id)
            if tag == "GPSInfo":
                for gps_tag_id, gps_value in value.items():
                    gps_tag = GPSTAGS.get(gps_tag_id, gps_tag_id)
                    gps_info[gps_tag] = gps_value
        if not gps_info:
            return None

        def dms_to_decimal(dms, ref):
            d, m, s = float(dms[0]), float(dms[1]), float(dms[2])
            dec = d + m / 60 + s / 3600
            return -dec if ref in ["S", "W"] else dec

        lat = dms_to_decimal(gps_info["GPSLatitude"], gps_info["GPSLatitudeRef"])
        lon = dms_to_decimal(gps_info["GPSLongitude"], gps_info["GPSLongitudeRef"])
        return lat, lon
    except Exception:
        return None


def reverse_geocode(lat: float, lon: float) -> dict:
    """Nominatim reverse geocode → address dict."""
    url = f"https://nominatim.openstreetmap.org/reverse?lat={lat}&lon={lon}&format=json&addressdetails=1"
    req = urllib.request.Request(url, headers={"User-Agent": "HomeVault/1.0 (dev@hutchgroupllc.com)"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read())
    addr = data.get("address", {})
    house_number = addr.get("house_number", "")
    road = addr.get("road", "")
    city = addr.get("city") or addr.get("town") or addr.get("village", "")
    state = addr.get("state", "")
    postcode = addr.get("postcode", "")
    full = f"{house_number} {road}, {city}, {state} {postcode}".strip(", ")
    return {
        "address": full, "house_number": house_number, "road": road,
        "city": city, "state": state, "postcode": postcode,
        "latitude": lat, "longitude": lon, "address_source": "gps_exif"
    }


def claude_vision_extract(image_path: str) -> dict:
    """Use Claude Vision to read address from house photo."""
    with open(image_path, "rb") as f:
        image_data = base64.standard_b64encode(f.read()).decode("utf-8")

    ext = image_path.rsplit(".", 1)[-1].lower()
    media_type = {"jpg": "image/jpeg", "jpeg": "image/jpeg",
                  "png": "image/png", "webp": "image/webp"}.get(ext, "image/jpeg")

    message = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=256,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_data}},
                {"type": "text", "text": (
                    "Look at this house photo. Extract any visible address information "
                    "(house number on building, street sign, mailbox, etc.).\n\n"
                    'Return ONLY a JSON object: {"house_number":"","road":"","city":"","state":"","postcode":"","confidence":"high|medium|low"}\n\n'
                    "If you cannot see any address information, set confidence to low."
                )}
            ]
        }]
    )

    text = message.content[0].text.strip()
    if "{" in text:
        json_str = text[text.index("{"):text.rindex("}") + 1]
        addr = json.loads(json_str)
        full = f"{addr.get('house_number','')} {addr.get('road','')}, {addr.get('city','')}, {addr.get('state','')} {addr.get('postcode','')}".strip(", ")
        return {
            "address": full,
            "house_number": addr.get("house_number", ""),
            "road": addr.get("road", ""),
            "city": addr.get("city", ""),
            "state": addr.get("state", ""),
            "postcode": addr.get("postcode", ""),
            "latitude": None, "longitude": None,
            "address_source": "claude_vision",
            "confidence": addr.get("confidence", "low")
        }
    raise ValueError("Claude Vision returned unparseable response")


def detect_property(image_path: str) -> dict:
    """
    Main entry. Returns address dict.
    Priority: GPS EXIF → Claude Vision → raises ValueError
    """
    # 1. Try GPS EXIF
    coords = get_exif_gps(image_path)
    if coords:
        result = reverse_geocode(*coords)
        if result.get("road"):
            return result

    # 2. Claude Vision
    result = claude_vision_extract(image_path)
    if result.get("confidence") != "low" and result.get("road"):
        return result

    raise ValueError("Could not determine address. No GPS data and no visible address in photo.")
