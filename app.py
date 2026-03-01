import os
import uuid
from dotenv import load_dotenv
load_dotenv()

from flask import Flask, request, jsonify, render_template, redirect, url_for, send_from_directory
from werkzeug.utils import secure_filename
from database import get_db, init_db
from property_detector import detect_property
from comps_engine import get_comps

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = "uploads"
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # 20MB
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "heic"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

# ── Init DB on startup ────────────────────────────────────────────────────────
with app.app_context():
    init_db()

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/scan", methods=["POST"])
def scan():
    """Process uploaded house photo → extract address → fetch comps → save."""
    manual_address = request.form.get("manual_address", "").strip()
    manual_only = request.form.get("manual_only") == "1"

    photo_path = None

    # Handle photo upload (unless manual only)
    if not manual_only and "photo" in request.files:
        file = request.files["photo"]
        if file and file.filename and allowed_file(file.filename):
            ext = file.filename.rsplit(".", 1)[1].lower()
            filename = f"{uuid.uuid4().hex}.{ext}"
            photo_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(photo_path)

    # Resolve address
    if manual_only and manual_address:
        # Manual address — normalize into address dict
        addr = {
            "address": manual_address,
            "house_number": "", "road": manual_address.split(",")[0],
            "city": "", "state": "", "postcode": "",
            "latitude": None, "longitude": None,
            "address_source": "manual"
        }
    elif photo_path:
        try:
            addr = detect_property(photo_path)
            # Allow manual address to override AI result
            if manual_address:
                addr["address"] = manual_address
                addr["address_source"] = "manual_override"
        except ValueError as e:
            if manual_address:
                addr = {"address": manual_address, "house_number": "",
                        "road": manual_address.split(",")[0], "city": "",
                        "state": "", "postcode": "", "latitude": None,
                        "longitude": None, "address_source": "manual"}
            else:
                return jsonify({"error": str(e)}), 422
    else:
        return jsonify({"error": "Please upload a photo or enter an address."}), 400

    # Save property to DB
    db = get_db()
    cur = db.execute(
        """INSERT INTO properties
           (address, house_number, road, city, state, postcode,
            latitude, longitude, address_source, photo_path)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (addr["address"], addr.get("house_number"), addr.get("road"),
         addr.get("city"), addr.get("state"), addr.get("postcode"),
         addr.get("latitude"), addr.get("longitude"),
         addr.get("address_source"), photo_path)
    )
    property_id = cur.lastrowid

    # Fetch and save comps
    comps = get_comps(addr["address"])
    for c in comps:
        db.execute(
            """INSERT INTO comps
               (property_id, address, sold_price, sold_price_fmt, sold_date,
                beds, baths, sqft, price_per_sqft, lot_size, year_built,
                days_on_market, home_type, photo_url, listing_url,
                latitude, longitude, source)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (property_id, c["address"], c["sold_price"], c["sold_price_fmt"],
             c["sold_date"], c["beds"], c["baths"], c["sqft"], c["price_per_sqft"],
             c["lot_size"], c["year_built"], c["days_on_market"], c["home_type"],
             c["photo_url"], c["listing_url"], c["latitude"], c["longitude"], c["source"])
        )
    db.commit()
    db.close()

    return jsonify({"property_id": property_id, "address": addr["address"], "comps_count": len(comps)})


@app.route("/property/<int:property_id>")
def property_detail(property_id):
    db = get_db()
    prop = db.execute("SELECT * FROM properties WHERE id = ?", (property_id,)).fetchone()
    if not prop:
        db.close()
        return "Property not found", 404
    comps = db.execute(
        "SELECT * FROM comps WHERE property_id = ? ORDER BY sold_date DESC",
        (property_id,)
    ).fetchall()
    db.close()
    return render_template("property.html", prop=prop, comps=comps)


@app.route("/collection")
def collection():
    db = get_db()
    properties = db.execute(
        "SELECT * FROM properties ORDER BY created_at DESC"
    ).fetchall()
    db.close()
    return render_template("collection.html", properties=properties)


@app.route("/api/favorite/<int:property_id>", methods=["POST"])
def toggle_favorite(property_id):
    db = get_db()
    prop = db.execute("SELECT favorited FROM properties WHERE id = ?", (property_id,)).fetchone()
    if not prop:
        db.close()
        return jsonify({"error": "Not found"}), 404
    new_val = 0 if prop["favorited"] else 1
    db.execute("UPDATE properties SET favorited = ? WHERE id = ?", (new_val, property_id))
    db.commit()
    db.close()
    return jsonify({"favorited": bool(new_val)})


@app.route("/api/notes/<int:property_id>", methods=["POST"])
def save_notes(property_id):
    notes = request.json.get("notes", "")
    db = get_db()
    db.execute("UPDATE properties SET notes = ? WHERE id = ?", (notes, property_id))
    db.commit()
    db.close()
    return jsonify({"ok": True})


@app.route("/api/property/<int:property_id>", methods=["DELETE"])
def delete_property(property_id):
    db = get_db()
    db.execute("DELETE FROM comps WHERE property_id = ?", (property_id,))
    db.execute("DELETE FROM properties WHERE id = ?", (property_id,))
    db.commit()
    db.close()
    return jsonify({"ok": True})


@app.route("/api/comps/<int:property_id>")
def api_comps(property_id):
    db = get_db()
    comps = db.execute(
        "SELECT * FROM comps WHERE property_id = ? ORDER BY sold_date DESC",
        (property_id,)
    ).fetchall()
    db.close()
    return jsonify([dict(c) for c in comps])


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "homevault-ai"})


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 5000)))
