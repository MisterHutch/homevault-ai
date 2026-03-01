import os
import json
import urllib.request
import urllib.parse

RAPIDAPI_KEY = os.environ.get("RAPIDAPI_KEY")


def fetch_zillow_comps(address: str, radius: float = 0.5) -> list:
    if not RAPIDAPI_KEY:
        return []
    params = urllib.parse.urlencode({
        "location": address,
        "status_type": "RecentlySold",
        "home_type": "Houses",
        "sort": "Newest",
        "doz": "12m"
    })
    headers = {
        "X-RapidAPI-Key": RAPIDAPI_KEY,
        "X-RapidAPI-Host": "zillow-com1.p.rapidapi.com"
    }
    req = urllib.request.Request(
        f"https://zillow-com1.p.rapidapi.com/propertyExtendedSearch?{params}",
        headers=headers
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read())

    comps = []
    for p in data.get("props", [])[:20]:
        price = p.get("price", 0)
        sqft = p.get("livingArea")
        comps.append({
            "address": p.get("address", ""),
            "sold_price": price,
            "sold_price_fmt": f"${price:,.0f}" if price else "N/A",
            "sold_date": p.get("soldDate", ""),
            "beds": p.get("bedrooms"),
            "baths": p.get("bathrooms"),
            "sqft": sqft,
            "price_per_sqft": round(price / sqft) if price and sqft else None,
            "lot_size": p.get("lotAreaValue"),
            "year_built": p.get("yearBuilt"),
            "days_on_market": p.get("daysOnMarket"),
            "home_type": p.get("homeType", ""),
            "photo_url": p.get("imgSrc", ""),
            "listing_url": f"https://www.zillow.com{p.get('detailUrl', '')}",
            "latitude": p.get("latitude"),
            "longitude": p.get("longitude"),
            "source": "zillow"
        })
    return comps


def fetch_redfin_comps(address: str) -> list:
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; HomeVault/1.0)",
        "Accept": "application/json"
    }

    # Step 1: Autocomplete to get region
    geo_url = f"https://www.redfin.com/stingray/do/location-autocomplete?location={urllib.parse.quote(address)}&count=1&v=2"
    req = urllib.request.Request(geo_url, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = resp.read().decode("utf-8")
        raw = raw[4:] if raw.startswith("{}&&") else raw
        geo = json.loads(raw)

    rows = geo.get("payload", {}).get("sections", [{}])[0].get("rows", [])
    if not rows:
        return []

    region_id = rows[0].get("id", {}).get("tableId")
    region_type = rows[0].get("id", {}).get("type")
    if not region_id:
        return []

    # Step 2: Fetch sold homes
    sold_url = (
        f"https://www.redfin.com/stingray/api/gis?al=1"
        f"&region_id={region_id}&region_type={region_type}"
        f"&sold_within_days=365&status=9&num_homes=20&v=8"
    )
    req2 = urllib.request.Request(sold_url, headers=headers)
    with urllib.request.urlopen(req2, timeout=15) as resp:
        raw2 = resp.read().decode("utf-8")
        raw2 = raw2[4:] if raw2.startswith("{}&&") else raw2
        sold = json.loads(raw2)

    comps = []
    for h in sold.get("payload", {}).get("homes", []):
        d = h.get("homeData", {})
        price = d.get("priceInfo", {}).get("amount", 0)
        comps.append({
            "address": d.get("addressInfo", {}).get("formattedStreetLine", ""),
            "sold_price": price,
            "sold_price_fmt": f"${price:,.0f}" if price else "N/A",
            "sold_date": d.get("lastSaleData", {}).get("lastSoldDate", ""),
            "beds": d.get("beds"),
            "baths": d.get("baths"),
            "sqft": d.get("sqFt", {}).get("value"),
            "price_per_sqft": d.get("pricePerSqFt", {}).get("value"),
            "lot_size": None,
            "year_built": d.get("yearBuilt", {}).get("value"),
            "days_on_market": None,
            "home_type": "SINGLE_FAMILY",
            "photo_url": "",
            "listing_url": f"https://www.redfin.com{d.get('url', '')}",
            "latitude": d.get("latLong", {}).get("latitude"),
            "longitude": d.get("latLong", {}).get("longitude"),
            "source": "redfin"
        })
    return comps


def get_comps(address: str, radius: float = 0.5) -> list:
    """Fetch comps: Zillow first, Redfin fallback."""
    try:
        comps = fetch_zillow_comps(address, radius)
        if comps:
            return comps
    except Exception as e:
        print(f"[WARN] Zillow failed: {e}")

    try:
        return fetch_redfin_comps(address)
    except Exception as e:
        print(f"[WARN] Redfin failed: {e}")

    return []
