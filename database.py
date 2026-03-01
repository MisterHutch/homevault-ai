import sqlite3
import os

DATABASE = os.environ.get("DATABASE_URL", "homevault.db")

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS properties (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            address TEXT NOT NULL,
            house_number TEXT,
            road TEXT,
            city TEXT,
            state TEXT,
            postcode TEXT,
            latitude REAL,
            longitude REAL,
            address_source TEXT,
            photo_path TEXT,
            notes TEXT,
            favorited INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS comps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            property_id INTEGER REFERENCES properties(id) ON DELETE CASCADE,
            address TEXT,
            sold_price INTEGER,
            sold_price_fmt TEXT,
            sold_date TEXT,
            beds REAL,
            baths REAL,
            sqft INTEGER,
            price_per_sqft INTEGER,
            lot_size INTEGER,
            year_built INTEGER,
            days_on_market INTEGER,
            home_type TEXT,
            photo_url TEXT,
            listing_url TEXT,
            latitude REAL,
            longitude REAL,
            source TEXT,
            fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()
    print("[DB] Initialized.")
