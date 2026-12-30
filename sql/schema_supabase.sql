-- ==============================================================================
-- VidyaSetu — Govt School Awareness & Connected E-Library Portal
-- Complete PostgreSQL Schema for Supabase (9 Normalized Tables + Views + Trigger)
-- Run this script once in Supabase SQL Editor (or via psycopg setup).
-- ==============================================================================

-- 1. Publishers
CREATE TABLE IF NOT EXISTS publishers (
    publisher_id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    country VARCHAR(80)
);

-- 2. Programmes (School Classes / Streams / Academic Branches)
CREATE TABLE IF NOT EXISTS programmes (
    programme_id SERIAL PRIMARY KEY,
    code VARCHAR(16) NOT NULL UNIQUE,
    programme_name VARCHAR(120) NOT NULL
);

-- 3. Books (Main Library Physical & Open Library Catalog)
CREATE TABLE IF NOT EXISTS books (
    book_id SERIAL PRIMARY KEY,
    isbn_13 VARCHAR(13) UNIQUE,
    title VARCHAR(255) NOT NULL,
    publisher_id INT REFERENCES publishers(publisher_id) ON DELETE SET NULL,
    pub_year INT CHECK (pub_year BETWEEN 1450 AND 2100),
    cover_url TEXT,
    source_provider VARCHAR(32) NOT NULL DEFAULT 'manual',
    cached_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Book Authors (Normalized 1NF/2NF multi-author mapping with ON DELETE CASCADE)
CREATE TABLE IF NOT EXISTS book_authors (
    book_id INT NOT NULL REFERENCES books(book_id) ON DELETE CASCADE,
    author_name VARCHAR(150) NOT NULL,
    PRIMARY KEY (book_id, author_name)
);

-- 5. Book Copies (Physical Library Stock & QR Circulation Tokens per Programme)
CREATE TABLE IF NOT EXISTS book_copies (
    copy_id SERIAL PRIMARY KEY,
    book_id INT NOT NULL REFERENCES books(book_id) ON DELETE CASCADE,
    programme_id INT NOT NULL REFERENCES programmes(programme_id) ON DELETE CASCADE,
    qr_code_token VARCHAR(64) NOT NULL UNIQUE,
    total_copies INT NOT NULL CHECK (total_copies >= 0),
    available_copies INT NOT NULL CHECK (available_copies >= 0 AND available_copies <= total_copies)
);

-- 6. Students (School / Campus Borrowers keyed by Student ID / USN)
CREATE TABLE IF NOT EXISTS students (
    usn VARCHAR(20) PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    programme_id INT NOT NULL REFERENCES programmes(programme_id),
    semester SMALLINT CHECK (semester BETWEEN 1 AND 12)
);

-- 7. Book Lending (Check-out and Return Ledger)
CREATE TABLE IF NOT EXISTS book_lending (
    lending_id SERIAL PRIMARY KEY,
    copy_id INT NOT NULL REFERENCES book_copies(copy_id) ON DELETE CASCADE,
    usn VARCHAR(20) NOT NULL REFERENCES students(usn) ON DELETE CASCADE,
    date_out TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    due_date TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '14 days'),
    returned_at TIMESTAMPTZ
);

-- 8. Digital Resources (Cache-first E-Library: OpenAlex, DOAB, Gutendex, NPTEL, NDLI, DIKSHA, NCERT, SWAYAM)
CREATE TABLE IF NOT EXISTS digital_resources (
    resource_id SERIAL PRIMARY KEY,
    external_id VARCHAR(255) NOT NULL UNIQUE,
    source_type VARCHAR(24) NOT NULL CHECK (
        source_type IN ('openalex', 'doab', 'gutendex', 'nptel', 'ndli', 'diksha', 'ncert', 'swayam')
    ),
    title TEXT NOT NULL,
    authors_summary TEXT,
    pub_year INT,
    access_url TEXT NOT NULL,
    pdf_or_epub_url TEXT,
    abstract_text TEXT,
    programme_id INT REFERENCES programmes(programme_id) ON DELETE SET NULL,
    cached_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. Awareness Programs (Govt School Scholarships, Learning Portals, STEM & Digital Safety)
CREATE TABLE IF NOT EXISTS awareness_programs (
    awareness_id SERIAL PRIMARY KEY,
    slug VARCHAR(100) NOT NULL UNIQUE,
    title VARCHAR(200) NOT NULL,
    category VARCHAR(40) NOT NULL CHECK (
        category IN ('scholarship', 'e_learning', 'stem_innovation', 'digital_safety', 'career_exam', 'health_welfare')
    ),
    target_programme_id INT REFERENCES programmes(programme_id) ON DELETE SET NULL,
    summary TEXT NOT NULL,
    eligibility TEXT NOT NULL,
    benefits TEXT NOT NULL,
    action_steps TEXT NOT NULL,
    official_url TEXT NOT NULL,
    is_featured BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ==============================================================================
-- SQL Views (Live Joined Inventory, Catalog, Analytics & Overdue Reports)
-- ==============================================================================

CREATE OR REPLACE VIEW v_available_books AS
SELECT
    b.book_id,
    b.isbn_13,
    b.title,
    b.pub_year,
    b.cover_url,
    b.source_provider,
    p.name AS publisher_name,
    COALESCE(STRING_AGG(ba.author_name, ', ' ORDER BY ba.author_name), 'Unknown Author') AS authors,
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

CREATE OR REPLACE VIEW v_catalog_books AS
SELECT
    b.book_id,
    b.isbn_13,
    b.title,
    b.pub_year,
    b.cover_url,
    b.source_provider,
    b.cached_at,
    p.name AS publisher_name,
    COALESCE(STRING_AGG(DISTINCT ba.author_name, ', '), 'Unknown Author') AS authors,
    COALESCE(SUM(bc.total_copies), 0) AS total_copies,
    COALESCE(SUM(bc.available_copies), 0) AS available_copies
FROM books b
LEFT JOIN publishers p ON b.publisher_id = p.publisher_id
LEFT JOIN book_authors ba ON b.book_id = ba.book_id
LEFT JOIN book_copies bc ON b.book_id = bc.book_id
GROUP BY b.book_id, b.isbn_13, b.title, b.pub_year, b.cover_url, b.source_provider, b.cached_at, p.name;

CREATE OR REPLACE VIEW v_branch_inventory AS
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

CREATE OR REPLACE VIEW v_overdue_loans AS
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
    (bl.returned_at IS NULL AND bl.due_date < NOW()) AS is_overdue,
    GREATEST(0, EXTRACT(DAY FROM (NOW() - bl.due_date))::INT) AS days_overdue
FROM book_lending bl
JOIN book_copies bc ON bl.copy_id = bc.copy_id
JOIN books b ON bc.book_id = b.book_id
JOIN programmes pr ON bc.programme_id = pr.programme_id
JOIN students s ON bl.usn = s.usn;

-- ==============================================================================
-- PL/pgSQL Trigger: Atomic Physical Stock Synchronization
-- ==============================================================================

CREATE OR REPLACE FUNCTION fn_sync_copy_stock()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' AND NEW.returned_at IS NULL THEN
        UPDATE book_copies
        SET available_copies = available_copies - 1
        WHERE copy_id = NEW.copy_id AND available_copies > 0;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'No available copies left for copy_id %', NEW.copy_id;
        END IF;
    ELSIF TG_OP = 'UPDATE' AND OLD.returned_at IS NULL AND NEW.returned_at IS NOT NULL THEN
        UPDATE book_copies
        SET available_copies = available_copies + 1
        WHERE copy_id = NEW.copy_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_book_lending_stock ON book_lending;
CREATE TRIGGER trg_book_lending_stock
AFTER INSERT OR UPDATE OF returned_at ON book_lending
FOR EACH ROW EXECUTE FUNCTION fn_sync_copy_stock();

-- ==============================================================================
-- RPC Helpers for PostgREST / Supabase REST API Compatibility
-- ==============================================================================

CREATE OR REPLACE FUNCTION rpc_scan_lending(p_qr_code_token TEXT, p_usn TEXT)
RETURNS JSONB AS $$
DECLARE
    v_copy_id INT;
    v_book_title TEXT;
    v_available INT;
    v_total INT;
    v_active_lending_id INT;
    v_student_exists BOOLEAN;
BEGIN
    SELECT EXISTS(SELECT 1 FROM students WHERE UPPER(usn) = UPPER(p_usn)) INTO v_student_exists;
    IF NOT v_student_exists THEN
        RAISE EXCEPTION 'Student USN/ID % not found', p_usn;
    END IF;

    SELECT bc.copy_id, b.title, bc.available_copies, bc.total_copies
    INTO v_copy_id, v_book_title, v_available, v_total
    FROM book_copies bc
    JOIN books b ON bc.book_id = b.book_id
    WHERE UPPER(bc.qr_code_token) = UPPER(p_qr_code_token);

    IF v_copy_id IS NULL THEN
        RAISE EXCEPTION 'QR code token % not found', p_qr_code_token;
    END IF;

    SELECT lending_id INTO v_active_lending_id
    FROM book_lending
    WHERE copy_id = v_copy_id AND UPPER(usn) = UPPER(p_usn) AND returned_at IS NULL
    ORDER BY date_out DESC
    LIMIT 1;

    IF v_active_lending_id IS NOT NULL THEN
        UPDATE book_lending
        SET returned_at = NOW()
        WHERE lending_id = v_active_lending_id;

        SELECT available_copies INTO v_available FROM book_copies WHERE copy_id = v_copy_id;

        RETURN jsonb_build_object(
            'action', 'returned',
            'lending_id', v_active_lending_id,
            'copy_id', v_copy_id,
            'qr_code_token', p_qr_code_token,
            'usn', p_usn,
            'book_title', v_book_title,
            'available_copies', v_available,
            'total_copies', v_total
        );
    ELSE
        INSERT INTO book_lending (copy_id, usn)
        VALUES (v_copy_id, p_usn)
        RETURNING lending_id INTO v_active_lending_id;

        SELECT available_copies INTO v_available FROM book_copies WHERE copy_id = v_copy_id;

        RETURN jsonb_build_object(
            'action', 'checked_out',
            'lending_id', v_active_lending_id,
            'copy_id', v_copy_id,
            'qr_code_token', p_qr_code_token,
            'usn', p_usn,
            'book_title', v_book_title,
            'available_copies', v_available,
            'total_copies', v_total
        );
    END IF;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION rpc_heavy_borrowers(p_min_loans INT DEFAULT 1)
RETURNS TABLE (
    usn VARCHAR(20),
    full_name VARCHAR(120),
    branch_code VARCHAR(16),
    total_loans BIGINT,
    active_loans BIGINT,
    overdue_loans BIGINT
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        s.usn,
        s.full_name,
        pr.code AS branch_code,
        COUNT(bl.lending_id) AS total_loans,
        COUNT(bl.lending_id) FILTER (WHERE bl.returned_at IS NULL) AS active_loans,
        COUNT(bl.lending_id) FILTER (WHERE bl.returned_at IS NULL AND bl.due_date < NOW()) AS overdue_loans
    FROM students s
    JOIN programmes pr ON s.programme_id = pr.programme_id
    JOIN book_lending bl ON s.usn = bl.usn
    GROUP BY s.usn, s.full_name, pr.code
    HAVING COUNT(bl.lending_id) >= p_min_loans
    ORDER BY active_loans DESC, total_loans DESC;
END;
$$ LANGUAGE plpgsql;

-- ==============================================================================
-- Supabase PostgREST Role Permissions (required when running raw DDL in SQL Editor)
-- ==============================================================================
GRANT USAGE ON SCHEMA public TO anon, authenticated, service_role;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO service_role;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO service_role;

