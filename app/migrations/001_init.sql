CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('restaurant','ngo')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE restaurants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL, phone TEXT NOT NULL, address TEXT NOT NULL, city TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE ngos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL, phone TEXT NOT NULL, address TEXT NOT NULL, city TEXT NOT NULL,
    registration_no TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE donations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    food_name TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    servings INTEGER NOT NULL CHECK (servings > 0),
    prepared_at TEXT,
    expires_at TEXT NOT NULL,
    pickup_location TEXT NOT NULL,
    pickup_from TEXT NOT NULL,
    pickup_until TEXT NOT NULL,
    handling_info TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'available'
        CHECK (status IN ('available','claimed','collected','expired','cancelled')),
    claimed_by_ngo_id INTEGER REFERENCES ngos(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (pickup_until > pickup_from)
);
CREATE INDEX idx_donations_status_expiry ON donations(status, expires_at);
CREATE INDEX idx_donations_restaurant ON donations(restaurant_id);
CREATE TABLE claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    donation_id INTEGER NOT NULL UNIQUE REFERENCES donations(id) ON DELETE CASCADE,
    ngo_id INTEGER NOT NULL REFERENCES ngos(id),
    status TEXT NOT NULL DEFAULT 'claimed' CHECK (status IN ('claimed','collected','cancelled')),
    claimed_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_claims_ngo ON claims(ngo_id, status);
CREATE TABLE collection_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id INTEGER NOT NULL UNIQUE REFERENCES claims(id) ON DELETE CASCADE,
    collected_at TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    confirmed_by INTEGER NOT NULL REFERENCES users(id)
);
