-- ==============================================================================
-- VidyaSetu — Local SQLite Schema Mirror (Demo Fallback Only)
-- Automatically used ONLY when DATABASE_URL and SUPABASE_URL are not set in .env.
-- Mirrors all 9 normalized tables, views, and stock-synchronization triggers.
-- ==============================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS publishers (
    publisher_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    country TEXT
);

CREATE TABLE IF NOT EXISTS programmes (
    programme_id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    programme_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS books (
    book_id INTEGER PRIMARY KEY AUTOINCREMENT,
    isbn_13 TEXT UNIQUE,
    title TEXT NOT NULL,
    publisher_id INTEGER REFERENCES publishers(publisher_id) ON DELETE SET NULL,
    pub_year INTEGER CHECK (pub_year BETWEEN 1450 AND 2100),
    cover_url TEXT,
    source_provider TEXT NOT NULL DEFAULT 'manual',
    cached_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS book_authors (
    book_id INTEGER NOT NULL REFERENCES books(book_id) ON DELETE CASCADE,
    author_name TEXT NOT NULL,
    PRIMARY KEY (book_id, author_name)
);

CREATE TABLE IF NOT EXISTS book_copies (
    copy_id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL REFERENCES books(book_id) ON DELETE CASCADE,
    programme_id INTEGER NOT NULL REFERENCES programmes(programme_id) ON DELETE CASCADE,
    qr_code_token TEXT NOT NULL UNIQUE,
    total_copies INTEGER NOT NULL CHECK (total_copies >= 0),
    available_copies INTEGER NOT NULL CHECK (available_copies >= 0 AND available_copies <= total_copies)
);

CREATE TABLE IF NOT EXISTS students (
    usn TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    programme_id INTEGER NOT NULL REFERENCES programmes(programme_id),
    semester INTEGER CHECK (semester BETWEEN 1 AND 12)
);

CREATE TABLE IF NOT EXISTS book_lending (
    lending_id INTEGER PRIMARY KEY AUTOINCREMENT,
    copy_id INTEGER NOT NULL REFERENCES book_copies(copy_id) ON DELETE CASCADE,
    usn TEXT NOT NULL REFERENCES students(usn) ON DELETE CASCADE,
    date_out TEXT NOT NULL DEFAULT (datetime('now')),
    due_date TEXT NOT NULL DEFAULT (datetime('now', '+14 days')),
    returned_at TEXT
);

CREATE TABLE IF NOT EXISTS digital_resources (
    resource_id INTEGER PRIMARY KEY AUTOINCREMENT,
    external_id TEXT NOT NULL UNIQUE,
    source_type TEXT NOT NULL CHECK (
        source_type IN ('openalex', 'doab', 'gutendex', 'nptel', 'ndli', 'diksha', 'ncert', 'swayam')
    ),
    title TEXT NOT NULL,
    authors_summary TEXT,
    pub_year INTEGER,
    access_url TEXT NOT NULL,
    pdf_or_epub_url TEXT,
    abstract_text TEXT,
    programme_id INTEGER REFERENCES programmes(programme_id) ON DELETE SET NULL,
    cached_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS awareness_programs (
    awareness_id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    category TEXT NOT NULL CHECK (
        category IN ('scholarship', 'e_learning', 'stem_innovation', 'digital_safety', 'career_exam', 'health_welfare')
    ),
    target_programme_id INTEGER REFERENCES programmes(programme_id) ON DELETE SET NULL,
    summary TEXT NOT NULL,
    eligibility TEXT NOT NULL,
    benefits TEXT NOT NULL,
    action_steps TEXT NOT NULL,
    official_url TEXT NOT NULL,
    is_featured INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

DROP VIEW IF EXISTS v_available_books;
CREATE VIEW v_available_books AS
SELECT
    b.book_id,
    b.isbn_13,
    b.title,
    b.pub_year,
    b.cover_url,
    b.source_provider,
    p.name AS publisher_name,
    COALESCE(GROUP_CONCAT(ba.author_name, ', '), 'Unknown Author') AS authors,
    pr.programme_id,
    pr.code AS branch_code,
    pr.programme_name,
    bc.copy_id,
    bc.qr_code_token,
    bc.available_copies,
    bc.total_copies
FROM books b
LEFT JOIN publishers p ON b.publisher_id = p.publisher_id
LEFT JOIN book_authors ba ON b.book_id = ba.book_id
JOIN book_copies bc ON b.book_id = bc.book_id
JOIN programmes pr ON bc.programme_id = pr.programme_id
GROUP BY
    b.book_id, b.isbn_13, b.title, b.pub_year, b.cover_url, b.source_provider,
    p.name, pr.programme_id, pr.code, pr.programme_name,
    bc.copy_id, bc.qr_code_token, bc.available_copies, bc.total_copies;

DROP VIEW IF EXISTS v_catalog_books;
CREATE VIEW v_catalog_books AS
SELECT
    b.book_id,
    b.isbn_13,
    b.title,
    b.pub_year,
    b.cover_url,
    b.source_provider,
    b.cached_at,
    p.name AS publisher_name,
    COALESCE(GROUP_CONCAT(DISTINCT ba.author_name), 'Unknown Author') AS authors,
    COALESCE(SUM(bc.total_copies), 0) AS total_copies,
    COALESCE(SUM(bc.available_copies), 0) AS available_copies
FROM books b
LEFT JOIN publishers p ON b.publisher_id = p.publisher_id
LEFT JOIN book_authors ba ON b.book_id = ba.book_id
LEFT JOIN book_copies bc ON b.book_id = bc.book_id
GROUP BY b.book_id, b.isbn_13, b.title, b.pub_year, b.cover_url, b.source_provider, b.cached_at, p.name;

DROP VIEW IF EXISTS v_branch_inventory;
CREATE VIEW v_branch_inventory AS
SELECT
    pr.programme_id,
    pr.code AS branch_code,
    pr.programme_name,
    COUNT(DISTINCT bc.book_id) AS distinct_titles,
    COALESCE(SUM(bc.total_copies), 0) AS total_copies,
    COALESCE(SUM(bc.available_copies), 0) AS available_copies,
    COALESCE(SUM(bc.total_copies - bc.available_copies), 0) AS checked_out_copies
FROM programmes pr
LEFT JOIN book_copies bc ON pr.programme_id = bc.programme_id
GROUP BY pr.programme_id, pr.code, pr.programme_name
ORDER BY pr.code;

DROP VIEW IF EXISTS v_overdue_loans;
CREATE VIEW v_overdue_loans AS
SELECT
    bl.lending_id,
    bl.copy_id,
    bc.qr_code_token,
    b.book_id,
    b.title AS book_title,
    pr.code AS branch_code,
    s.usn,
    s.full_name AS student_name,
    s.email AS student_email,
    bl.date_out,
    bl.due_date,
    bl.returned_at,
    CASE WHEN bl.returned_at IS NULL AND datetime(bl.due_date) < datetime('now') THEN 1 ELSE 0 END AS is_overdue,
    CASE
        WHEN bl.returned_at IS NULL AND datetime(bl.due_date) < datetime('now')
        THEN CAST(MAX(0, julianday('now') - julianday(bl.due_date)) AS INTEGER)
        ELSE 0
    END AS days_overdue
FROM book_lending bl
JOIN book_copies bc ON bl.copy_id = bc.copy_id
JOIN books b ON bc.book_id = b.book_id
JOIN programmes pr ON bc.programme_id = pr.programme_id
JOIN students s ON bl.usn = s.usn;

DROP TRIGGER IF EXISTS trg_book_lending_insert_stock;
CREATE TRIGGER trg_book_lending_insert_stock
AFTER INSERT ON book_lending
FOR EACH ROW
WHEN NEW.returned_at IS NULL
BEGIN
    SELECT CASE
        WHEN (SELECT available_copies FROM book_copies WHERE copy_id = NEW.copy_id) <= 0
        THEN RAISE(ABORT, 'No available copies left for this copy_id')
    END;
    UPDATE book_copies
    SET available_copies = available_copies - 1
    WHERE copy_id = NEW.copy_id;
END;

DROP TRIGGER IF EXISTS trg_book_lending_return_stock;
CREATE TRIGGER trg_book_lending_return_stock
AFTER UPDATE OF returned_at ON book_lending
FOR EACH ROW
WHEN OLD.returned_at IS NULL AND NEW.returned_at IS NOT NULL
BEGIN
    UPDATE book_copies
    SET available_copies = available_copies + 1
    WHERE copy_id = NEW.copy_id;
END;
