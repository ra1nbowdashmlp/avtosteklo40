CREATE TABLE IF NOT EXISTS orders(
 id INTEGER PRIMARY KEY, plate TEXT NOT NULL, brand TEXT, model TEXT, vtype TEXT, works TEXT,
 date TEXT, time TEXT, phone TEXT, total REAL DEFAULT 0, prepaid INTEGER DEFAULT 0,
 prepay REAL DEFAULT 0, method TEXT, status TEXT DEFAULT 'new', notified INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
