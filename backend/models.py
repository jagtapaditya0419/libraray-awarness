"""Pydantic schemas for requests and responses."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class ScanLendingRequest(BaseModel):
    qr_code_token: str = Field(..., min_length=2, max_length=64)
    usn: str = Field(..., min_length=2, max_length=20)


class CreateBookCopyRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    authors: list[str] = Field(default_factory=lambda: ["Unknown Author"])
    isbn_13: Optional[str] = Field(default=None, max_length=13)
    publisher_name: str = Field(default="School Library Press", min_length=1, max_length=150)
    publisher_country: Optional[str] = Field(default="India", max_length=80)
    pub_year: Optional[int] = Field(default=None, ge=1450, le=2100)
    cover_url: Optional[str] = None
    source_provider: str = Field(default="manual", max_length=32)
    programme_code: str = Field(..., min_length=2, max_length=16)
    qr_code_token: Optional[str] = Field(default=None, max_length=64)
    total_copies: int = Field(default=3, ge=1, le=500)


class ImportCatalogBookRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    authors: list[str] = Field(default_factory=list)
    isbn_13: Optional[str] = Field(default=None, max_length=13)
    publisher_name: Optional[str] = Field(default="Open Library Catalog", max_length=150)
    pub_year: Optional[int] = Field(default=None, ge=1450, le=2100)
    cover_url: Optional[str] = None
    source_provider: str = Field(default="openlibrary", max_length=32)
    programme_code: Optional[str] = Field(default=None, max_length=16)
    add_physical_copies: int = Field(default=0, ge=0, le=100)


class CreateStudentRequest(BaseModel):
    usn: str = Field(..., min_length=3, max_length=20)
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=150)
    programme_code: str = Field(..., min_length=2, max_length=16)
    semester: int = Field(default=1, ge=1, le=12)


class CreateAwarenessRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    category: str = Field(
        ...,
        pattern="^(scholarship|e_learning|stem_innovation|digital_safety|career_exam|health_welfare)$",
    )
    programme_code: Optional[str] = Field(default=None, max_length=16)
    summary: str = Field(..., min_length=10)
    eligibility: str = Field(..., min_length=3)
    benefits: str = Field(..., min_length=3)
    action_steps: str = Field(..., min_length=3)
    official_url: str = Field(..., min_length=8)
    is_featured: bool = True


class AuthLoginRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=150)
    password: str = Field(..., min_length=4, max_length=128)
    purpose: str = Field(default="scholarships", min_length=2, max_length=80)
    custom_note: Optional[str] = Field(default=None, max_length=200)


class AuthRegisterRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=150)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: str = Field(..., pattern="^(student|teacher|librarian)$")
    purpose: str = Field(default="scholarships", min_length=2, max_length=80)
    usn: Optional[str] = Field(default=None, max_length=20)
    librarian_pin: Optional[str] = Field(default=None, max_length=32)
    custom_note: Optional[str] = Field(default=None, max_length=200)
