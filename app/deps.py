"""Shared FastAPI dependencies, authorization guards, file upload helpers, and scoring engine."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import Cookie, Depends, HTTPException, UploadFile, status

from app.auth import SESSION_COOKIE_NAME, fetch_user_from_cookie
from app.database import get_db, get_upload_root, utc_now_iso

ALLOWED_MATERIAL_EXTS = {".pdf", ".txt", ".doc", ".docx", ".ppt", ".pptx", ".png", ".jpg", ".jpeg"}
ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def get_optional_user(
    sm_session: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    conn: sqlite3.Connection = Depends(get_db),
) -> Optional[dict]:
    """Return authenticated user dict or None."""
    return fetch_user_from_cookie(conn, sm_session)


def get_current_user(user: Optional[dict] = Depends(get_optional_user)) -> dict:
    """Require any authenticated active user."""
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    return user


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """Require authenticated admin role."""
    if user["role"] != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required.")
    return user


def require_student(user: dict = Depends(get_current_user)) -> dict:
    """Require authenticated student role."""
    if user["role"] != "student":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student access required.")
    return user


def get_student_group_ids(conn: sqlite3.Connection, student_id: int) -> list[int]:
    """Return list of group IDs assigned to a student."""
    rows = conn.execute("SELECT group_id FROM student_groups WHERE student_id = ?", (student_id,)).fetchall()
    return [int(r["group_id"]) for r in rows]


def student_can_access(
    conn: sqlite3.Connection,
    student_id: int,
    target_all: int,
    link_table: str,
    fk_column: str,
    item_id: int,
) -> bool:
    """Check whether a student can access an item targeted to all or specific groups."""
    if int(target_all) == 1:
        return True
    row = conn.execute(
        f"""
        SELECT 1 FROM {link_table} lg
        JOIN student_groups sg ON sg.group_id = lg.group_id
        WHERE lg.{fk_column} = ? AND sg.student_id = ?
        LIMIT 1
        """,
        (item_id, student_id),
    ).fetchone()
    return row is not None


async def save_upload_file(
    upload: UploadFile,
    subdir: str,
    allowed_exts: set[str],
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> tuple[str, str]:
    """Validate and persist an uploaded file safely, returning (relative_path, original_filename)."""
    original_name = Path(upload.filename or "file").name
    ext = Path(original_name).suffix.lower()
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(allowed_exts))}",
        )

    data = await upload.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File exceeds 10 MB size limit.")

    upload_root = get_upload_root()
    target_dir = (upload_root / subdir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}{ext}"
    dest = (target_dir / safe_name).resolve()
    if not dest.is_relative_to(upload_root.resolve()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid upload path.")
    dest.write_bytes(data)
    return f"{subdir}/{safe_name}", original_name


def resolve_upload_path(relative_path: str) -> Path:
    """Resolve a stored relative upload path safely within the upload root."""
    if not relative_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    root = get_upload_root().resolve()
    candidate = (root / relative_path).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    return candidate


def parse_iso_utc(ts: str) -> datetime:
    """Parse an ISO-8601 timestamp string into a UTC-aware datetime."""
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def finalize_attempt(
    conn: sqlite3.Connection,
    attempt_id: int,
    answers_map: Optional[dict[int, Optional[str]]] = None,
    timed_out: bool = False,
) -> dict:
    """Grade and finalize an attempt, saving answers and computing score with negative marking."""
    attempt = conn.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
    if not attempt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attempt not found.")
    if attempt["status"] != "in_progress":
        return dict(attempt)

    assessment = conn.execute("SELECT * FROM assessments WHERE id = ?", (attempt["assessment_id"],)).fetchone()
    questions = conn.execute(
        "SELECT * FROM questions WHERE assessment_id = ? ORDER BY sort_order ASC, id ASC",
        (attempt["assessment_id"],),
    ).fetchall()

    # Load existing saved answers if none explicitly passed (e.g. auto-expire)
    existing_rows = conn.execute(
        "SELECT question_id, selected_option FROM attempt_answers WHERE attempt_id = ?",
        (attempt_id,),
    ).fetchall()
    merged_answers: dict[int, Optional[str]] = {
        int(r["question_id"]): r["selected_option"] for r in existing_rows
    }
    if answers_map:
        for qid, opt in answers_map.items():
            merged_answers[int(qid)] = opt.upper() if opt else None

    neg = float(assessment["negative_marking"] or 0.0)
    score = 0.0
    total_marks = 0.0
    correct_count = 0
    wrong_count = 0
    unanswered_count = 0

    for q in questions:
        qid = int(q["id"])
        q_marks = float(q["marks"] or 1.0)
        total_marks += q_marks
        selected = merged_answers.get(qid)
        if selected not in ("A", "B", "C", "D"):
            selected = None

        if selected is None:
            unanswered_count += 1
            is_correct = 0
        elif selected == q["correct_option"]:
            correct_count += 1
            is_correct = 1
            score += q_marks
        else:
            wrong_count += 1
            is_correct = 0
            score -= neg

        conn.execute(
            """INSERT INTO attempt_answers (attempt_id, question_id, selected_option, is_correct)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(attempt_id, question_id)
               DO UPDATE SET selected_option = excluded.selected_option, is_correct = excluded.is_correct""",
            (attempt_id, qid, selected, is_correct),
        )

    score = round(max(0.0, score), 2)
    total_marks = round(total_marks, 2)
    final_status = "timed_out" if timed_out else "submitted"
    now_iso = utc_now_iso()

    conn.execute(
        """UPDATE attempts
           SET submitted_at = ?, score = ?, total_marks = ?,
               correct_count = ?, wrong_count = ?, unanswered_count = ?, status = ?
           WHERE id = ?""",
        (now_iso, score, total_marks, correct_count, wrong_count, unanswered_count, final_status, attempt_id),
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone())
