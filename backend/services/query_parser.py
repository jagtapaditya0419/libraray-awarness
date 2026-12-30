"""Smart book & portal query parser supporting multi-field intent, synonyms, fuzzy matching, and web expansion."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

CLASS_ALIASES: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\b(class\s*8|8th|std\s*8|cls08)\b", re.I), "CLS08", "Class 8"),
    (re.compile(r"\b(class\s*9|9th|std\s*9|cls09)\b", re.I), "CLS09", "Class 9"),
    (re.compile(r"\b(class\s*10|10th|std\s*10|sslc|matric|cls10)\b", re.I), "CLS10", "Class 10"),
    (re.compile(r"\b(class\s*11|class\s*12|11th|12th|puc|sci12)\b", re.I), "SCI12", "Class 11-12"),
    (re.compile(r"\b(cs_stem|cse|computer science|coding|atal|tinkering)\b", re.I), "CS_STEM", "CS & STEM"),
    (re.compile(r"\b(comp|olympiad|scholarship|nmms|competitive)\b", re.I), "COMP", "Competitive"),
]

SYNONYMS: dict[str, list[str]] = {
    "maths": ["mathematics", "math"],
    "math": ["mathematics"],
    "sci": ["science"],
    "bio": ["biology", "science"],
    "soc": ["social", "politics"],
    "social": ["politics", "social science"],
    "eng": ["english", "grammar"],
    "kan": ["kannada"],
    "cs": ["computer", "algorithms", "database", "operating", "software"],
    "cse": ["computer", "algorithms", "database", "operating", "software"],
    "dbms": ["database", "elmasri", "navathe"],
    "os": ["operating", "silberschatz"],
    "algo": ["algorithms", "cormen"],
    "ai": ["artificial", "intelligence", "russell", "norvig"],
    "ktbs": ["karnataka", "textbook", "society"],
    "kseab": ["karnataka", "sslc"],
    "dsert": ["karnataka"],
    "sslc": ["class 10", "karnataka"],
    "puc": ["class 11", "class 12", "science"],
}

STOP_WORDS = {
    "a", "an", "the", "of", "for", "and", "or", "in", "on", "to", "by", "with", "from",
    "book", "books", "textbook", "textbooks", "class", "std", "board", "education",
}


@dataclass
class ParsedBookQuery:
    raw: str
    clean_keywords: str
    subject_tokens: list[str] = field(default_factory=list)
    expanded_tokens: list[str] = field(default_factory=list)
    isbn: str | None = None
    year: int | None = None
    programme_code: str | None = None
    class_label: str | None = None
    author_hint: str | None = None
    publisher_hint: str | None = None
    title_hint: str | None = None
    web_query: str = ""

    def detected_filters(self) -> list[dict[str, str]]:
        filters: list[dict[str, str]] = []
        if self.class_label:
            filters.append({"label": "Class / Stream", "value": self.class_label})
        if self.author_hint:
            filters.append({"label": "Author", "value": self.author_hint})
        if self.publisher_hint:
            filters.append({"label": "Publisher", "value": self.publisher_hint})
        if self.year:
            filters.append({"label": "Year", "value": str(self.year)})
        if self.isbn:
            filters.append({"label": "ISBN", "value": self.isbn})
        return filters


def fuzzy_word_match(token: str, words: list[str], threshold: float = 0.78) -> bool:
    """Return True if token matches any word cleanly or via small typo similarity."""
    if len(token) < 4:
        return any(token in w for w in words if len(w) >= 3)
    for w in words:
        if len(w) < 4:
            continue
        if token in w or w in token:
            return True
        if abs(len(w) - len(token)) <= 2 and SequenceMatcher(None, token, w).ratio() >= threshold:
            return True
    return False


def parse_book_query(raw_query: str) -> ParsedBookQuery:
    raw = (raw_query or "").strip()
    if not raw:
        return ParsedBookQuery(raw="", clean_keywords="", web_query="")

    working = raw
    author_hint: str | None = None
    publisher_hint: str | None = None
    title_hint: str | None = None
    isbn: str | None = None
    year: int | None = None
    programme_code: str | None = None
    class_label: str | None = None

    # 1. Explicit fielded prefixes: author:..., publisher:..., title:..., year:..., isbn:...
    for key in ("author", "publisher", "title", "isbn", "year"):
        pattern = re.compile(rf"\b{key}:\s*(\"[^\"]+\"|[^\s]+)", re.I)
        match = pattern.search(working)
        if match:
            val = match.group(1).strip('"').strip()
            working = pattern.sub(" ", working).strip()
            if key == "author":
                author_hint = val
            elif key == "publisher":
                publisher_hint = val
            elif key == "title":
                title_hint = val
            elif key == "isbn":
                digits = re.sub(r"[^0-9Xx]", "", val)
                if len(digits) in {10, 13}:
                    isbn = digits
            elif key == "year" and val.isdigit():
                yr = int(val)
                if 1450 <= yr <= 2035:
                    year = yr

    # 2. Detect standalone ISBN-10 / ISBN-13 (with or without hyphens)
    if not isbn:
        isbn_match = re.search(r"\b(?:97[89][\s-]?)?(?:\d[\s-]?){9}[\dXx]\b", working)
        if isbn_match:
            digits = re.sub(r"[^0-9Xx]", "", isbn_match.group(0))
            if len(digits) in {10, 13}:
                isbn = digits
                working = working.replace(isbn_match.group(0), " ").strip()

    # 3. Detect "by <Author>" natural phrasing (e.g., "Database Systems by Elmasri")
    by_match = re.search(r"\bby\s+([a-zA-Z.\s]{2,40})$", working, re.I)
    if by_match and not author_hint:
        author_hint = by_match.group(1).strip()
        working = working[: by_match.start()].strip()

    # 4. Detect 4-digit publication year (e.g., 2023, 2020, 1998)
    if not year:
        year_match = re.search(r"\b(1[5-9]\d{2}|20[0-3]\d)\b", working)
        if year_match:
            year = int(year_match.group(1))
            working = re.sub(rf"\b{year_match.group(1)}\b", " ", working).strip()

    # 5. Detect class / grade / branch aliases and strip class phrase from subject tokens
    working_without_class = working
    for pat, code, label in CLASS_ALIASES:
        if pat.search(working_without_class):
            programme_code = code
            class_label = label
            working_without_class = pat.sub(" ", working_without_class).strip()
            break

    clean_keywords = re.sub(r"\s+", " ", working).strip()
    raw_subject_tokens = [
        t.lower()
        for t in re.findall(r"[a-zA-Z0-9]+", working_without_class)
        if t.lower() not in STOP_WORDS and (len(t) >= 2 or t.isdigit())
    ]

    # Expand common Indian school/CS abbreviations (maths -> mathematics, dbms -> database, etc.)
    expanded: list[str] = []
    for tok in raw_subject_tokens:
        if tok not in expanded:
            expanded.append(tok)
        for syn in SYNONYMS.get(tok, []):
            if syn not in expanded:
                expanded.append(syn)

    # Smart web query expansion so "class 8" or "karnataka" fetches textbooks instead of legal manuals
    web_query = clean_keywords or raw
    lower_raw = raw.lower()
    if programme_code in {"CLS08", "CLS09", "CLS10", "SCI12"} and "textbook" not in lower_raw:
        if "karnataka" in lower_raw or "ktbs" in lower_raw or "kseab" in lower_raw:
            web_query = f"Karnataka {class_label} textbook {working_without_class}".strip()
        elif not raw_subject_tokens:
            web_query = f"NCERT {class_label} textbook"
        else:
            web_query = f"NCERT {class_label} {' '.join(raw_subject_tokens)}".strip()
    elif ("karnataka" in lower_raw or "ktbs" in lower_raw) and "textbook" not in lower_raw:
        web_query = f"{raw} textbook school".strip()

    return ParsedBookQuery(
        raw=raw,
        clean_keywords=clean_keywords,
        subject_tokens=raw_subject_tokens,
        expanded_tokens=expanded,
        isbn=isbn,
        year=year,
        programme_code=programme_code,
        class_label=class_label,
        author_hint=author_hint,
        publisher_hint=publisher_hint,
        title_hint=title_hint,
        web_query=web_query,
    )
