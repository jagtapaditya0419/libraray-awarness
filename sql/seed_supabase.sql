-- ==============================================================================
-- VidyaSetu — Seed Data (>= 6 realistic rows per table)
-- Includes Govt School NCERT/Reference Books + Canonical CS Textbooks + Awareness
-- ==============================================================================

-- 1. Publishers (8 rows)
INSERT INTO publishers (name, country) VALUES
    ('NCERT', 'India'),
    ('Karnataka Textbook Society', 'India'),
    ('National Book Trust India', 'India'),
    ('Pearson Education', 'United States'),
    ('Wiley', 'United States'),
    ('MIT Press', 'United States'),
    ('O''Reilly Media', 'United States'),
    ('Oxford University Press', 'United Kingdom')
ON CONFLICT (name) DO NOTHING;

-- 2. Programmes (6 rows: School Grades + STEM/Competitive Prep)
INSERT INTO programmes (code, programme_name) VALUES
    ('CLS08', 'Class 8 — Middle School Foundation'),
    ('CLS09', 'Class 9 — Secondary Foundation'),
    ('CLS10', 'Class 10 — SSLC / Board Exam Prep'),
    ('SCI12', 'Class 11-12 — Science & Mathematics (PUC)'),
    ('CS_STEM', 'Computer Science, Coding & Atal Tinkering Lab'),
    ('COMP', 'Scholarships, Olympiads & Competitive Prep')
ON CONFLICT (code) DO NOTHING;

-- 3. Books (11 rows: 6 Govt School Core Books + 5 Canonical CS Textbooks)
-- Note: Cover URLs use Open Library Cover IDs (/b/id/...) rather than /b/isbn/ per 2026 rules.
INSERT INTO books (isbn_13, title, publisher_id, pub_year, cover_url, source_provider) VALUES
    ('9788174506368', 'Science: Textbook for Class X', (SELECT publisher_id FROM publishers WHERE name = 'NCERT'), 2023, NULL, 'manual'),
    ('9788174506344', 'Mathematics: Textbook for Class X', (SELECT publisher_id FROM publishers WHERE name = 'NCERT'), 2023, NULL, 'manual'),
    ('9788174508928', 'Democratic Politics - II (Class X Social Science)', (SELECT publisher_id FROM publishers WHERE name = 'NCERT'), 2023, NULL, 'manual'),
    ('9788174505354', 'Science: Textbook for Class VIII', (SELECT publisher_id FROM publishers WHERE name = 'NCERT'), 2023, NULL, 'manual'),
    ('9788123748924', 'Wings of Fire (School Edition)', (SELECT publisher_id FROM publishers WHERE name = 'National Book Trust India'), 2020, 'https://covers.openlibrary.org/b/id/8231856-M.jpg', 'manual'),
    ('9780198077541', 'High School English Grammar and Composition', (SELECT publisher_id FROM publishers WHERE name = 'Oxford University Press'), 2021, NULL, 'manual'),
    ('9780133970777', 'Fundamentals of Database Systems', (SELECT publisher_id FROM publishers WHERE name = 'Pearson Education'), 2016, 'https://covers.openlibrary.org/b/id/8260452-M.jpg', 'openlibrary'),
    ('9780133943030', 'Software Engineering', (SELECT publisher_id FROM publishers WHERE name = 'Pearson Education'), 2015, 'https://covers.openlibrary.org/b/id/8259283-M.jpg', 'openlibrary'),
    ('9781119800361', 'Operating System Concepts', (SELECT publisher_id FROM publishers WHERE name = 'Wiley'), 2018, 'https://covers.openlibrary.org/b/id/10521270-M.jpg', 'openlibrary'),
    ('9780262046305', 'Introduction to Algorithms', (SELECT publisher_id FROM publishers WHERE name = 'MIT Press'), 2022, 'https://covers.openlibrary.org/b/id/12622056-M.jpg', 'openlibrary'),
    ('9780134610993', 'Artificial Intelligence: A Modern Approach', (SELECT publisher_id FROM publishers WHERE name = 'Pearson Education'), 2020, 'https://covers.openlibrary.org/b/id/10590364-M.jpg', 'openlibrary')
ON CONFLICT (isbn_13) DO NOTHING;

-- 4. Book Authors (Normalized multi-author rows)
INSERT INTO book_authors (book_id, author_name) VALUES
    ((SELECT book_id FROM books WHERE isbn_13 = '9788174506368'), 'NCERT Editorial Board'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9788174506344'), 'NCERT Mathematics Panel'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9788174508928'), 'NCERT Social Science Panel'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9788174505354'), 'NCERT Science Panel'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9788123748924'), 'A. P. J. Abdul Kalam'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9788123748924'), 'Arun Tiwari'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780198077541'), 'P. C. Wren'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780198077541'), 'H. Martin'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780133970777'), 'Ramez Elmasri'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780133970777'), 'Shamkant B. Navathe'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780133943030'), 'Ian Sommerville'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9781119800361'), 'Abraham Silberschatz'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9781119800361'), 'Peter B. Galvin'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9781119800361'), 'Greg Gagne'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780262046305'), 'Thomas H. Cormen'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780262046305'), 'Charles E. Leiserson'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780262046305'), 'Ronald L. Rivest'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780262046305'), 'Clifford Stein'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780134610993'), 'Stuart Russell'),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780134610993'), 'Peter Norvig')
ON CONFLICT (book_id, author_name) DO NOTHING;

-- 5. Book Copies (Physical library inventory + QR codes)
INSERT INTO book_copies (book_id, programme_id, qr_code_token, total_copies, available_copies) VALUES
    ((SELECT book_id FROM books WHERE isbn_13 = '9788174506368'), (SELECT programme_id FROM programmes WHERE code = 'CLS10'), 'CLS10-SCI-001', 12, 12),
    ((SELECT book_id FROM books WHERE isbn_13 = '9788174506344'), (SELECT programme_id FROM programmes WHERE code = 'CLS10'), 'CLS10-MTH-001', 10, 10),
    ((SELECT book_id FROM books WHERE isbn_13 = '9788174508928'), (SELECT programme_id FROM programmes WHERE code = 'CLS10'), 'CLS10-SOC-001', 8, 8),
    ((SELECT book_id FROM books WHERE isbn_13 = '9788174505354'), (SELECT programme_id FROM programmes WHERE code = 'CLS08'), 'CLS08-SCI-001', 10, 10),
    ((SELECT book_id FROM books WHERE isbn_13 = '9788123748924'), (SELECT programme_id FROM programmes WHERE code = 'COMP'), 'COMP-BIO-001', 6, 6),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780198077541'), (SELECT programme_id FROM programmes WHERE code = 'CLS09'), 'CLS09-ENG-001', 7, 7),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780133970777'), (SELECT programme_id FROM programmes WHERE code = 'CS_STEM'), 'CSE-DBMS-001', 5, 5),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780133943030'), (SELECT programme_id FROM programmes WHERE code = 'CS_STEM'), 'CSE-SE-001', 4, 4),
    ((SELECT book_id FROM books WHERE isbn_13 = '9781119800361'), (SELECT programme_id FROM programmes WHERE code = 'CS_STEM'), 'CSE-OS-001', 4, 4),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780262046305'), (SELECT programme_id FROM programmes WHERE code = 'CS_STEM'), 'CSE-ALGO-001', 4, 4),
    ((SELECT book_id FROM books WHERE isbn_13 = '9780134610993'), (SELECT programme_id FROM programmes WHERE code = 'CS_STEM'), 'CSE-AI-001', 3, 3)
ON CONFLICT (qr_code_token) DO NOTHING;

-- 6. Students (7 Govt School & STEM Learners)
INSERT INTO students (usn, full_name, email, programme_id, semester) VALUES
    ('GS26CLS1001', 'Aarav Kulkarni', 'aarav.k@govtschool.edu.in', (SELECT programme_id FROM programmes WHERE code = 'CLS10'), 2),
    ('GS26CLS1002', 'Ananya Gowda', 'ananya.g@govtschool.edu.in', (SELECT programme_id FROM programmes WHERE code = 'CLS10'), 2),
    ('GS26CLS0801', 'Karthik Nayak', 'karthik.n@govtschool.edu.in', (SELECT programme_id FROM programmes WHERE code = 'CLS08'), 1),
    ('GS26CLS0901', 'Divya Sharma', 'divya.s@govtschool.edu.in', (SELECT programme_id FROM programmes WHERE code = 'CLS09'), 1),
    ('GS26SCI1201', 'Rohan Deshmukh', 'rohan.d@govtschool.edu.in', (SELECT programme_id FROM programmes WHERE code = 'SCI12'), 4),
    ('GS26STEM001', 'Sneha Patil', 'sneha.p@govtschool.edu.in', (SELECT programme_id FROM programmes WHERE code = 'CS_STEM'), 5),
    ('GS26STEM002', 'Vikram Rao', 'vikram.r@govtschool.edu.in', (SELECT programme_id FROM programmes WHERE code = 'CS_STEM'), 5)
ON CONFLICT (usn) DO NOTHING;

-- 7. Book Lending (6 rows: trigger automatically decrements available_copies for active loans!)
-- Guard against duplicate seeding on re-run by checking empty table
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM book_lending LIMIT 1) THEN
        -- Active loans (trigger decrements available_copies)
        INSERT INTO book_lending (copy_id, usn, date_out, due_date, returned_at) VALUES
            ((SELECT copy_id FROM book_copies WHERE qr_code_token = 'CLS10-SCI-001'), 'GS26CLS1001', NOW() - INTERVAL '4 days', NOW() + INTERVAL '10 days', NULL),
            ((SELECT copy_id FROM book_copies WHERE qr_code_token = 'CLS10-MTH-001'), 'GS26CLS1001', NOW() - INTERVAL '20 days', NOW() - INTERVAL '6 days', NULL),
            ((SELECT copy_id FROM book_copies WHERE qr_code_token = 'COMP-BIO-001'), 'GS26CLS1002', NOW() - INTERVAL '3 days', NOW() + INTERVAL '11 days', NULL),
            ((SELECT copy_id FROM book_copies WHERE qr_code_token = 'CSE-DBMS-001'), 'GS26STEM001', NOW() - INTERVAL '18 days', NOW() - INTERVAL '4 days', NULL),
            ((SELECT copy_id FROM book_copies WHERE qr_code_token = 'CSE-ALGO-001'), 'GS26STEM001', NOW() - INTERVAL '2 days', NOW() + INTERVAL '12 days', NULL),
            -- Returned historical loan (does not decrement available_copies)
            ((SELECT copy_id FROM book_copies WHERE qr_code_token = 'CLS08-SCI-001'), 'GS26CLS0801', NOW() - INTERVAL '25 days', NOW() - INTERVAL '11 days', NOW() - INTERVAL '12 days');
    END IF;
END $$;

-- 8. Digital Resources (8 pre-seeded verified Indian & Open-Access E-Library entries)
INSERT INTO digital_resources (external_id, source_type, title, authors_summary, pub_year, access_url, pdf_or_epub_url, abstract_text, programme_id) VALUES
    (
        'diksha-ncert-portal',
        'diksha',
        'DIKSHA — Digital Infrastructure for Knowledge Sharing (NCERT QR Textbooks)',
        'Ministry of Education & NCERT',
        2026,
        'https://diksha.gov.in/',
        NULL,
        'Official Government of India portal providing free Class 1-12 interactive textbooks, QR-linked video lessons, practice worksheets, and multilingual school content.',
        (SELECT programme_id FROM programmes WHERE code = 'CLS10')
    ),
    (
        'ncert-epathshala-textbooks',
        'ncert',
        'NCERT ePathshala — Free Digital Textbooks (Classes I to XII)',
        'National Council of Educational Research and Training',
        2026,
        'https://epathshala.nic.in/',
        NULL,
        'Downloadable chapter-wise PDFs and flipbooks for NCERT Science, Mathematics, Social Science, English, and Regional Languages across all school grades.',
        (SELECT programme_id FROM programmes WHERE code = 'CLS08')
    ),
    (
        'ndli-school-corner',
        'ndli',
        'National Digital Library of India (NDLI) — School & STEM Repository',
        'IIT Kharagpur & Ministry of Education',
        2026,
        'https://ndl.iitkgp.ac.in/ch_search',
        NULL,
        'Aggregates 5.5 Lakh+ Indian educational resources including CBSE/State board materials, science simulations, audio books, and exam prep guides.',
        (SELECT programme_id FROM programmes WHERE code = 'SCI12')
    ),
    (
        'swayam-school-moocs',
        'swayam',
        'SWAYAM School & Foundation Courses (NCERT / NIOS)',
        'SWAYAM National Portal',
        2026,
        'https://swayam.gov.in/explorer?searchText=NCERT',
        NULL,
        'Free online school courses covering Class 9-12 Mathematics, Physics, Chemistry, Biology, Accountancy, and Computer Science.',
        (SELECT programme_id FROM programmes WHERE code = 'CLS09')
    ),
    (
        'nptel-noc26-ge79',
        'nptel',
        'NPTEL: Research Methodology & Scientific Thinking',
        'IIT Madras / NPTEL',
        2026,
        'https://onlinecourses.nptel.ac.in/noc26_ge79/preview',
        NULL,
        'Free verified IIT/IISc video lecture courseware accessible through SWAYAM/NPTEL for senior secondary STEM and college foundation learners.',
        (SELECT programme_id FROM programmes WHERE code = 'CS_STEM')
    ),
    (
        'nptel-python-joy',
        'nptel',
        'NPTEL: The Joy of Computing using Python',
        'Prof. Sudarshan Iyengar, IIT Ropar',
        2026,
        'https://swayam.gov.in/explorer?searchText=The+Joy+of+Computing+using+Python',
        NULL,
        'Beginner-friendly programming and computational thinking course ideal for Class 10-12 and Atal Tinkering Lab students.',
        (SELECT programme_id FROM programmes WHERE code = 'CS_STEM')
    ),
    (
        'gutendex-1342',
        'gutendex',
        'Pride and Prejudice (Public Domain English Classic)',
        'Jane Austen',
        1813,
        'https://www.gutenberg.org/ebooks/1342',
        'https://www.gutenberg.org/cache/epub/1342/pg1342.txt',
        'Classic English literature novel freely cached from Project Gutenberg via Gutendex for school English reading clubs.',
        (SELECT programme_id FROM programmes WHERE code = 'CLS09')
    ),
    (
        'gutendex-1661',
        'gutendex',
        'The Adventures of Sherlock Holmes',
        'Arthur Conan Doyle',
        1892,
        'https://www.gutenberg.org/ebooks/1661',
        'https://www.gutenberg.org/cache/epub/1661/pg1661.txt',
        'Public-domain mystery collection ideal for building analytical reading habits among school students.',
        (SELECT programme_id FROM programmes WHERE code = 'CLS08')
    )
ON CONFLICT (external_id) DO NOTHING;

-- 9. Awareness Programs (8 Govt School Student Awareness Guides)
INSERT INTO awareness_programs (slug, title, category, target_programme_id, summary, eligibility, benefits, action_steps, official_url, is_featured) VALUES
    (
        'nmms-scholarship',
        'NMMS — National Means-cum-Merit Scholarship Scheme',
        'scholarship',
        (SELECT programme_id FROM programmes WHERE code = 'CLS08'),
        'Central government scholarship supporting meritorious Class 8 government and aided school students to continue education through Class 12.',
        'Studying in Class 8 in a Government, Local Body, or Government-Aided school; minimum 55% in Class 7 (50% for SC/ST); annual parental income <= Rs. 3,50,000.',
        'Rs. 12,000 per year (Rs. 1,000/month) from Class 9 to Class 12 directly transferred via DBT.',
        '1. Check State SCERT notification in Aug-Oct. 2. Apply via school headmaster or NSP portal. 3. Appear for MAT & SAT selection test. 4. Verify Aadhaar-seeded bank account.',
        'https://scholarships.gov.in/',
        TRUE
    ),
    (
        'nsp-pre-post-matric',
        'National Scholarship Portal (NSP) — Pre-Matric & Post-Matric Schemes',
        'scholarship',
        (SELECT programme_id FROM programmes WHERE code = 'CLS10'),
        'Unified Government of India scholarship gateway for SC, ST, OBC, Minority, and Differently-Abled school students.',
        'Enrolled in recognized Government or Private schools (Classes 1-10 for Pre-Matric, Classes 11-12 for Post-Matric) meeting family income & attendance criteria.',
        'Annual maintenance allowance, book grant, and tuition fee support credited directly to student bank accounts.',
        '1. Complete One-Time Registration (OTR) on NSP. 2. Upload Income, Caste, and Bonafide School Certificate. 3. Submit for school-level verification before deadline.',
        'https://scholarships.gov.in/',
        TRUE
    ),
    (
        'pm-yasasvi-scheme',
        'PM YASASVI — Young Achievers Scholarship Award Scheme',
        'scholarship',
        (SELECT programme_id FROM programmes WHERE code = 'CLS09'),
        'Merit-based central financial assistance for OBC, EBC, and DNT students studying in top-performing Classes 9 and 11 schools.',
        'Students of OBC/EBC/DNT categories in Class 9 or Class 11 with parental annual income up to Rs. 2,50,000 and strong academic merit.',
        'Up to Rs. 75,000/year for Class 9-10 and Rs. 1,25,000/year for Class 11-12 covering school fees and hostel expenses.',
        '1. Check annual NTA/NSP announcement. 2. Keep caste, income, and Aadhaar documents ready. 3. Apply through NSP with school verification.',
        'https://yet.nta.ac.in/',
        TRUE
    ),
    (
        'diksha-pm-evidya',
        'DIKSHA & PM eVIDYA — Free QR Textbooks & Video Classes',
        'e_learning',
        (SELECT programme_id FROM programmes WHERE code = 'CLS10'),
        'Zero-cost digital learning ecosystem linking printed government school textbook QR codes directly to video explanations and quizzes.',
        'Open to all students and teachers across State Boards and CBSE/NCERT in India—no registration fee required.',
        'Free regional-language video lessons, NCERT PDFs, audio books, sign-language lessons, and practice tests accessible on mobile or school computers.',
        '1. Open DIKSHA portal or scan QR code printed on NCERT/State textbooks. 2. Select Board, Medium, and Class. 3. Download offline chapters for zero-internet study.',
        'https://diksha.gov.in/',
        TRUE
    ),
    (
        'inspire-awards-manak',
        'INSPIRE Awards — MANAK (Science & Innovation Grant)',
        'stem_innovation',
        (SELECT programme_id FROM programmes WHERE code = 'CLS08'),
        'Department of Science & Technology initiative encouraging creative science & technology ideas from Class 6-10 students.',
        'Students aged 10-15 studying in Classes 6 to 10 in any recognized Government or Private school (up to 5 nominations per school).',
        'Rs. 10,000 seed grant directly to selected students to build a working science prototype for District, State, and National exhibitions.',
        '1. Identify a real-life community problem. 2. Draft a 1-page innovation synopsis with your Science Teacher. 3. Submit via School E-MIAS portal between June and September.',
        'https://www.inspireawards-dst.gov.in/',
        TRUE
    ),
    (
        'atal-tinkering-labs',
        'Atal Tinkering Labs (ATL) — Robotics, 3D Printing & Coding',
        'stem_innovation',
        (SELECT programme_id FROM programmes WHERE code = 'CS_STEM'),
        'Hands-on maker space program in government and aided schools introducing Arduino, sensors, electronics, AI, and design thinking.',
        'Middle and High School students (Classes 6-12) at ATL-equipped schools or nearby hub-and-spoke partner government schools.',
        'Free access to electronics kits, 3D printers, Python/Scratch workshops, and national ATL Marathon competitions.',
        '1. Ask your school science/computer teacher about the nearest ATL hub. 2. Form a 3-student team. 3. Participate in monthly tinkering challenges and ATL Marathon.',
        'https://aim.gov.in/atl.php',
        FALSE
    ),
    (
        'cyber-safety-literacy',
        'Cyber Swachhta & Student Digital Safety Awareness',
        'digital_safety',
        (SELECT programme_id FROM programmes WHERE code = 'CLS09'),
        'Essential guide helping school students recognize OTP scams, phishing links, fake scholarship messages, and unsafe downloads.',
        'Every student using smartphones, school computer labs, or online scholarship/library portals.',
        'Protects student families from financial fraud and teaches safe password hygiene, cyberbullying reporting, and verified .gov.in URL checking.',
        '1. Verify scholarship links always end in .gov.in or .nic.in. 2. Never share Aadhaar OTP or bank PIN for receiving scholarships. 3. Report cyber issues at 1930 or cybercrime.gov.in.',
        'https://cybercrime.gov.in/',
        TRUE
    ),
    (
        'midday-health-career-prep',
        'Rashtriya Kishor Swasthya & Board Exam Career Guidance',
        'career_exam',
        (SELECT programme_id FROM programmes WHERE code = 'SCI12'),
        'Structured Class 10 & 12 stream selection guide covering Polytechnic, ITI, Science/Commerce/Arts PUC, and free Olympiad prep.',
        'Government high school students in Classes 9-12 planning post-SSLC or post-PUC pathways.',
        'Clarity on free government polytechnic admissions, Navodaya/Morarji Desai residential hostels, and NCERT career handbooks.',
        '1. Explore NCERT Tamanna aptitude guide with school counselor. 2. Compare Science, Commerce, Arts, ITI, and Diploma options. 3. Borrow exam prep books from the Main Library.',
        'https://ncert.nic.in/',
        FALSE
    )
ON CONFLICT (slug) DO NOTHING;
