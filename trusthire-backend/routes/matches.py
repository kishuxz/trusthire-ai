from __future__ import annotations

import re
from datetime import datetime, timezone
from io import BytesIO
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from database import get_supabase_admin
from dependencies import get_current_user

router = APIRouter(prefix="/api/matches", tags=["matches"])
candidates_router = APIRouter(prefix="/api/candidates", tags=["candidates"])

NAME_OVERRIDES: dict[str, str] = {
    "183dcae1-b991-475f-bdef-1ea768182fbe": "Kishore Kumar",
    "4ca32c78-3275-48f1-8b94-16cc7fd13769": "Andrej Karpathy",
    "8d61b339-0c82-4134-b20e-a3ceffe9486c": "Jordan Lee",
    "54f3c5a2-25ed-4bc1-9bd0-4a50aa35cb69": "Mohammed Fahad",
    "f5d4abde-20c3-40df-8f6c-e25bc7539cd7": "Ramcharan Suresh",
}


def _require_seeker(user: dict[str, Any]) -> None:
    if user.get("role") != "seeker":
        raise HTTPException(status_code=403, detail="seeker role required")


def _require_recruiter(user: dict[str, Any]) -> None:
    if user.get("role") != "recruiter":
        raise HTTPException(status_code=403, detail="recruiter role required")


def _normalize_name_candidate(value: Any) -> str | None:
    if value is None:
        return None
    name = str(value).strip()
    return name or None


def _derive_candidate_name_from_email(email: str, user_id: str) -> str:
    local = (email or "").split("@")[0].strip().lower()
    if local.startswith("demo."):
        local = local[len("demo.") :]

    if not local or local == "user":
        suffix = (user_id or "")[-6:] or "candidate"
        return f"User #{suffix}"

    cleaned = re.sub(r"[._-]+", " ", local).strip()
    cleaned = re.sub(r"([a-zA-Z])(\d)", r"\1 \2", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        suffix = (user_id or "")[-6:] or "candidate"
        return f"User #{suffix}"
    return " ".join(part.capitalize() for part in cleaned.split(" "))


def _extract_auth_metadata_name(auth_user: Any) -> str | None:
    if not auth_user:
        return None
    metadata = getattr(auth_user, "user_metadata", None) or {}
    return _normalize_name_candidate(metadata.get("name") or metadata.get("full_name"))


def _fetch_auth_metadata_name(supa, user_id: str) -> str | None:
    try:
        auth_user = supa.auth.admin.get_user_by_id(user_id)
        user_obj = getattr(auth_user, "user", None) if auth_user else None
        return _extract_auth_metadata_name(user_obj)
    except Exception:
        return None


def _build_gap_questions(gaps: list[Any]) -> list[str]:
    questions: list[str] = []
    for gap in gaps[:3]:
        skill = str(gap).strip()
        if not skill:
            continue
        questions.append(
            f"Their {skill} experience is unproven — ask: Walk me through how you would "
            f"approach {skill} in a production environment."
        )
    return questions


def _pdf_response(content: bytes, filename: str) -> StreamingResponse:
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return StreamingResponse(BytesIO(content), media_type="application/pdf", headers=headers)


def _wrap_text(text: str, max_width: float, font_name: str, font_size: float) -> list[str]:
    value = str(text or "").strip()
    if not value:
        return [""]
    words = value.replace("\n", " \n ").split()
    lines: list[str] = []
    current = ""
    for word in words:
        if word == "\n":
            if current:
                lines.append(current)
                current = ""
            lines.append("")
            continue
        candidate = word if not current else f"{current} {word}"
        if pdfmetrics.stringWidth(candidate, font_name, font_size) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
                current = word
            else:
                lines.append(word)
                current = ""
    if current:
        lines.append(current)
    return lines or [""]


def _draw_header(
    c: canvas.Canvas,
    width: float,
    y: float,
    margin: float,
    title: str,
    subtitle: str,
) -> float:
    c.setFont("Helvetica-Bold", 18)
    c.setFillColor(colors.black)
    c.drawCentredString(width / 2, y, title[:120])
    y -= 16
    c.setFont("Helvetica", 10)
    c.setFillColor(colors.gray)
    c.drawCentredString(width / 2, y, subtitle[:160])
    y -= 12
    c.setStrokeColor(colors.lightgrey)
    c.setLineWidth(0.8)
    c.line(margin, y, width - margin, y)
    c.setFillColor(colors.black)
    return y - 12


def _draw_section_header(c: canvas.Canvas, width: float, y: float, margin: float, text: str) -> float:
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.black)
    c.drawString(margin, y, text.upper())
    y -= 8
    c.setStrokeColor(colors.lightgrey)
    c.setLineWidth(0.6)
    c.line(margin, y, width - margin, y)
    return y - 10


def _draw_paragraph(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    width: float,
    font_size: float,
    italic: bool = False,
) -> float:
    font_name = "Helvetica-Oblique" if italic else "Helvetica"
    c.setFont(font_name, font_size)
    line_height = font_size * 1.2
    for line in _wrap_text(text, width, font_name, font_size):
        c.drawString(x, y, line)
        y -= line_height
    return y


def _draw_bullets(c: canvas.Canvas, items: list[str], x: float, y: float, width: float, font_size: float) -> float:
    c.setFont("Helvetica", font_size)
    line_height = font_size * 1.2
    bullet_indent = 15
    for item in items[:8]:
        lines = _wrap_text(str(item), width - bullet_indent, "Helvetica", font_size)
        if not lines:
            continue
        c.drawString(x, y, "•")
        c.drawString(x + bullet_indent, y, lines[0])
        y -= line_height
        for line in lines[1:]:
            c.drawString(x + bullet_indent, y, line)
            y -= line_height
    return y


def _pill_for_verdict(verdict: str) -> tuple[str, colors.Color]:
    v = str(verdict or "").lower()
    if v == "strong":
        return "[STRONG]", colors.green
    if v == "medium":
        return "[MED]", colors.orange
    return "[GAP]", colors.red


def _draw_footer(c: canvas.Canvas, width: float, margin: float) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.gray)
    c.drawCentredString(width / 2, margin - 10, f"Generated by TrustHire AI • {ts}")
    c.setFillColor(colors.black)


def _pick_relevant_chunks(chunks: list[dict[str, Any]], skill_evidence: list[dict[str, Any]], limit: int = 4) -> list[dict[str, Any]]:
    strong_skills = {
        str(x.get("skill", "")).lower()
        for x in skill_evidence
        if isinstance(x, dict) and str(x.get("rating", "")).lower() == "strong"
    }
    scored: list[tuple[int, dict[str, Any]]] = []
    for chunk in chunks:
        skills = [str(s).lower() for s in (chunk.get("skills_demonstrated") or [])]
        overlap = len(strong_skills.intersection(set(skills)))
        scored.append((overlap, chunk))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [row[1] for row in scored[:limit]]


def _draw_inline_skill_match(
    c: canvas.Canvas,
    x: float,
    y: float,
    width: float,
    skill: str,
    rating: str,
    evidence: str,
    body_font: float,
) -> float:
    c.setFont("Helvetica", body_font)
    c.drawString(x, y, "•")
    text_x = x + 15
    c.drawString(text_x, y, f"{skill} ")
    dx = text_x + pdfmetrics.stringWidth(f"{skill} ", "Helvetica", body_font)
    pill, color = _pill_for_verdict(rating)
    c.setFont("Helvetica-Bold", body_font)
    c.setFillColor(color)
    c.drawString(dx, y, pill)
    c.setFillColor(colors.black)
    dx += pdfmetrics.stringWidth(pill, "Helvetica-Bold", body_font) + 6
    rest = f"— {evidence}"
    lines = _wrap_text(rest, width - (dx - x), "Helvetica", body_font)
    c.setFont("Helvetica", body_font)
    c.drawString(dx, y, lines[0] if lines else "")
    y -= 14
    for line in lines[1:2]:
        c.drawString(text_x, y, line)
        y -= 14
    return y


def _render_recruiter_pdf(
    c: canvas.Canvas,
    match: dict[str, Any],
    brief: dict[str, Any],
    user_name: str,
    job_title: str,
    profile: dict[str, Any],
    chunks: list[dict[str, Any]],
    body_font_size: float,
) -> bool:
    width, height = A4
    left = 50
    right = 50
    top = 40
    bottom = 40
    y = height - top
    min_y = bottom + 16

    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(width / 2, y, user_name[:90])
    y -= 16
    c.setFont("Helvetica", 10)
    c.setFillColor(colors.HexColor("#666666"))
    c.drawCentredString(width / 2, y, f"Candidate for: {job_title}"[:120])
    y -= 14
    c.drawCentredString(
        width / 2,
        y,
        f"Match Score: {match.get('final_score', 0)} | Band: {str(match.get('band', '')).upper()} | Bias Risk: {str(match.get('bias_risk', 'low')).upper()}",
    )
    y -= 10
    c.setStrokeColor(colors.HexColor("#cccccc"))
    c.setLineWidth(0.5)
    c.line(left, y, width - right, y)
    y -= 8
    c.setFillColor(colors.black)

    def section(title: str) -> None:
        nonlocal y
        c.setFont("Helvetica-Bold", 11)
        c.drawString(left, y, title.upper())
        y -= 8
        c.setStrokeColor(colors.HexColor("#cccccc"))
        c.setLineWidth(0.5)
        c.line(left, y, width - right, y)
        y -= 8
        c.setFillColor(colors.black)

    section("Why Shortlisted")
    y = _draw_paragraph(c, str((brief or {}).get("headline", "")), left, y, width - left - right, body_font_size)
    y -= 6

    section("Skills Match")
    for row in (match.get("skill_evidence") or [])[:8]:
        y = _draw_inline_skill_match(
            c,
            left,
            y,
            width - left - right,
            str(row.get("skill", "")),
            str(row.get("rating", "")),
            str(row.get("evidence_text") or row.get("evidence") or ""),
            body_font_size,
        )
        if y <= min_y:
            return False
    y -= 6

    work_experience = profile.get("work_experience") or []
    if isinstance(work_experience, list) and work_experience:
        section("Work Experience")
        jobs_sorted = sorted(
            [j for j in work_experience if isinstance(j, dict)],
            key=lambda j: (
                str(j.get("end_date", "") or ""),
                str(j.get("start_date", "") or ""),
            ),
            reverse=True,
        )
        for job in jobs_sorted[:3]:
            if not isinstance(job, dict):
                continue
            company = str(job.get("company", "")).strip()
            role = str(job.get("role", "")).strip()
            start_date = str(job.get("start_date", "")).strip()
            end_date = str(job.get("end_date", "")).strip()
            c.setFont("Helvetica-Bold", body_font_size)
            c.drawString(left, y, company[:35])
            px = left + pdfmetrics.stringWidth(company[:35], "Helvetica-Bold", body_font_size) + 5
            c.setFont("Helvetica", body_font_size)
            c.drawString(px, y, f"| {role}"[:55])
            date_text = f"{start_date} — {end_date}" if start_date or end_date else ""
            if date_text:
                c.setFillColor(colors.HexColor("#666666"))
                c.drawRightString(width - right, y, date_text[:24])
                c.setFillColor(colors.black)
            y -= 14
            job_bullets = (job.get("achievement_bullets") or [])[:3]
            if isinstance(job_bullets, list) and job_bullets:
                for b in job_bullets:
                    y = _draw_bullets(c, [str(b)], left, y, width - left - right, body_font_size)
            else:
                desc = str(job.get("description", "")).strip()
                if desc:
                    y = _draw_bullets(c, [desc], left, y, width - left - right, body_font_size)
            y -= 2
            if y <= min_y:
                return False
        y -= 4

    section("Experience & Education")
    info_lines: list[str] = []
    if profile.get("years_of_experience") is not None:
        info_lines.append(f"{profile.get('years_of_experience')} years of experience")
    if profile.get("education_level") or profile.get("education_field"):
        info_lines.append(f"Education: {profile.get('education_level', '')} in {profile.get('education_field', '')}".strip())
    if profile.get("work_authorization"):
        info_lines.append(f"Work Authorization: {profile.get('work_authorization')}")
    certs = profile.get("certifications") or []
    if isinstance(certs, list) and certs:
        info_lines.append(f"Certifications: {', '.join(str(c) for c in certs)}")
    y = _draw_bullets(c, info_lines, left, y, width - left - right, body_font_size)
    y -= 6

    section("Relevant Experience & Projects")
    picked = _pick_relevant_chunks(chunks, match.get("skill_evidence") or [], limit=4)
    for chunk in picked:
        project_name = str(chunk.get("project_name", "Project"))
        tech_stack = ", ".join([str(t) for t in (chunk.get("tech_stack") or [])[:8]])
        c.setFont("Helvetica-Bold", body_font_size)
        c.drawString(left, y, project_name[:55])
        px = left + pdfmetrics.stringWidth(project_name[:55], "Helvetica-Bold", body_font_size) + 5
        c.setFont("Helvetica", body_font_size)
        c.drawString(px, y, f"| {tech_stack}"[:90])
        y -= 14
        for bullet in (chunk.get("achievement_bullets") or [])[:3]:
            y = _draw_bullets(c, [str(bullet)], left, y, width - left - right, body_font_size)
        y -= 4
        if y <= min_y:
            return False

    section("Things to Probe in Interview")
    gaps = match.get("gaps") or []
    probe_lines = [f"{gap} — Not found in profile. Probe this area during interview." for gap in gaps]
    y = _draw_bullets(c, probe_lines, left, y, width - left - right, body_font_size)
    y -= 6

    if y <= min_y:
        return False
    _draw_footer(c, width, bottom)
    return True


def _render_candidate_pdf(
    c: canvas.Canvas,
    match: dict[str, Any],
    brief: dict[str, Any],
    job_title: str,
    profile: dict[str, Any],
    chunks: list[dict[str, Any]],
    body_font_size: float,
) -> bool:
    width, height = A4
    left = 50
    right = 50
    top = 40
    bottom = 40
    y = height - top
    min_y = bottom + 16

    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(width / 2, y, "Interview Preparation Brief")
    y -= 16
    c.setFont("Helvetica", 10)
    c.setFillColor(colors.HexColor("#666666"))
    c.drawCentredString(width / 2, y, job_title[:120])
    y -= 14
    c.drawCentredString(
        width / 2,
        y,
        f"Your Match Score: {match.get('final_score', 0)} | Band: {str(match.get('band', '')).upper()}",
    )
    y -= 10
    c.setStrokeColor(colors.HexColor("#cccccc"))
    c.setLineWidth(0.5)
    c.line(left, y, width - right, y)
    y -= 8
    c.setFillColor(colors.black)

    def section(title: str) -> None:
        nonlocal y
        c.setFont("Helvetica-Bold", 11)
        c.drawString(left, y, title.upper())
        y -= 8
        c.setStrokeColor(colors.HexColor("#cccccc"))
        c.setLineWidth(0.5)
        c.line(left, y, width - right, y)
        y -= 8
        c.setFillColor(colors.black)

    section("Why You Were Shortlisted")
    y = _draw_paragraph(c, str((brief or {}).get("headline", "")), left, y, width - left - right, body_font_size)
    y -= 6

    work_experience = profile.get("work_experience") or []
    if isinstance(work_experience, list) and work_experience:
        section("Work Experience")
        jobs_sorted = sorted(
            [j for j in work_experience if isinstance(j, dict)],
            key=lambda j: (
                str(j.get("end_date", "") or ""),
                str(j.get("start_date", "") or ""),
            ),
            reverse=True,
        )
        for job in jobs_sorted[:3]:
            company = str(job.get("company", "")).strip()
            role = str(job.get("role", "")).strip()
            start_date = str(job.get("start_date", "")).strip()
            end_date = str(job.get("end_date", "")).strip()
            c.setFont("Helvetica-Bold", body_font_size)
            c.drawString(left, y, company[:35])
            px = left + pdfmetrics.stringWidth(company[:35], "Helvetica-Bold", body_font_size) + 5
            c.setFont("Helvetica", body_font_size)
            c.drawString(px, y, f"| {role}"[:55])
            date_text = f"{start_date} — {end_date}" if start_date or end_date else ""
            if date_text:
                c.setFillColor(colors.HexColor("#666666"))
                c.drawRightString(width - right, y, date_text[:24])
                c.setFillColor(colors.black)
            y -= 14
            job_bullets = (job.get("achievement_bullets") or [])[:3]
            if isinstance(job_bullets, list) and job_bullets:
                for b in job_bullets:
                    y = _draw_bullets(c, [str(b)], left, y, width - left - right, body_font_size)
            else:
                desc = str(job.get("description", "")).strip()
                if desc:
                    y = _draw_bullets(c, [desc], left, y, width - left - right, body_font_size)
            y -= 2
            if y <= min_y:
                return False
        y -= 4

    section("Projects That Got You Shortlisted")
    picked = _pick_relevant_chunks(chunks, match.get("skill_evidence") or [], limit=4)
    for chunk in picked:
        project_name = str(chunk.get("project_name", "Project"))
        source = str(chunk.get("source", "manual"))
        c.setFont("Helvetica-Bold", body_font_size)
        c.drawString(left, y, project_name[:65])
        px = left + pdfmetrics.stringWidth(project_name[:65], "Helvetica-Bold", body_font_size) + 5
        c.setFont("Helvetica", body_font_size)
        c.drawString(px, y, f"| {source}")
        y -= 14
        for bullet in (chunk.get("achievement_bullets") or [])[:3]:
            y = _draw_bullets(c, [str(bullet)], left, y, width - left - right, body_font_size)
        y -= 4
        if y <= min_y:
            return False

    section("Your Strengths for This Role")
    y = _draw_bullets(
        c,
        [str(v) for v in ((brief or {}).get("your_strengths_for_this_role") or [])],
        left,
        y,
        width - left - right,
        body_font_size,
    )
    y -= 6

    section("Brush Up On Before Interview")
    brush = (brief or {}).get("brush_up_on")
    if isinstance(brush, list) and brush:
        lines = [str(x) for x in brush]
    else:
        lines = [f"{gap} — review fundamentals and be ready to discuss your approach" for gap in (match.get("gaps") or [])]
    y = _draw_bullets(c, lines, left, y, width - left - right, body_font_size)
    y -= 6

    section("Prep Tip")
    y = _draw_paragraph(
        c,
        str((brief or {}).get("one_tip", "")),
        left,
        y,
        width - left - right,
        body_font_size,
        italic=True,
    )
    y -= 6

    if y <= min_y:
        return False
    _draw_footer(c, width, bottom)
    return True


def _build_recruiter_brief_fallback(match: dict[str, Any], job_title: str) -> dict[str, Any]:
    skill_evidence = match.get("skill_evidence") or []
    strong_skills = [
        str(item.get("skill", "")).strip()
        for item in skill_evidence
        if isinstance(item, dict) and str(item.get("rating", "")).lower() == "strong"
    ]
    strong_skills = [s for s in strong_skills if s][:3]
    if strong_skills:
        headline = (
            f"Strong evidence of {', '.join(strong_skills)} makes this candidate "
            f"a fit for the {job_title} role."
        )
    else:
        headline = f"This candidate shows relevant technical evidence for the {job_title} role."
    return {"headline": headline}


def _build_candidate_brief_fallback(match: dict[str, Any], job_title: str) -> dict[str, Any]:
    skill_evidence = match.get("skill_evidence") or []
    strengths = [
        str(item.get("skill", "")).strip()
        for item in skill_evidence
        if isinstance(item, dict) and str(item.get("rating", "")).lower() in {"strong", "medium"}
    ]
    strengths = [s for s in strengths if s][:5]
    gaps = [str(g).strip() for g in (match.get("gaps") or []) if str(g).strip()]
    if strengths:
        headline = f"You were shortlisted due to evidence in {', '.join(strengths[:3])} for the {job_title} role."
    else:
        headline = f"You were shortlisted based on overall profile relevance for the {job_title} role."
    tip = (
        f"Prepare concise examples for {', '.join(gaps[:2])} and connect prior work to this role."
        if gaps
        else "Prepare concise project stories with measurable impact and clear technical decisions."
    )
    return {
        "headline": headline,
        "your_strengths_for_this_role": strengths or ["Relevant project experience"],
        "brush_up_on": gaps,
        "one_tip": tip,
    }


def _draw_header_bar(
    c: canvas.Canvas,
    width: float,
    y: float,
    title: str,
    right_lines: list[str],
    bg_color: str,
) -> float:
    bar_h = 58
    c.setFillColor(colors.HexColor(bg_color))
    c.rect(0, y - bar_h, width, bar_h, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(28, y - 22, title[:56])
    c.setFont("Helvetica", 9)
    rx = width - 28
    r_y = y - 16
    for line in right_lines[:3]:
        c.drawRightString(rx, r_y, str(line)[:86])
        r_y -= 12
    c.setFillColor(colors.black)
    return y - bar_h - 12


def _draw_section_title(c: canvas.Canvas, x: float, y: float, text: str, color_hex: str) -> float:
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.HexColor(color_hex))
    c.drawString(x, y, text.upper())
    y -= 6
    c.setStrokeColor(colors.HexColor(color_hex))
    c.setLineWidth(0.8)
    c.line(x, y, 545, y)
    c.setFillColor(colors.black)
    return y - 8


def _draw_text_lines(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    max_width: float,
    size: float = 9,
    line_h: float = 13,
    font: str = "Helvetica",
) -> float:
    c.setFont(font, size)
    for line in _wrap_text(text, max_width, font, size):
        c.drawString(x, y, line)
        y -= line_h
    return y


def _draw_skill_line(c: canvas.Canvas, x: float, y: float, skill: str, rating: str, evidence: str) -> float:
    rating_l = str(rating or "").lower()
    color_hex = "#059669" if rating_l == "strong" else "#d97706" if rating_l == "medium" else "#dc2626"
    tag = "[STRONG]" if rating_l == "strong" else "[MED]" if rating_l == "medium" else "[GAP]"
    c.setFont("Helvetica", 9)
    c.drawString(x, y, "•")
    c.drawString(x + 12, y, f"{skill} ")
    dx = x + 12 + pdfmetrics.stringWidth(f"{skill} ", "Helvetica", 9)
    c.setFont("Helvetica-Bold", 9)
    c.setFillColor(colors.HexColor(color_hex))
    c.drawString(dx, y, tag)
    c.setFillColor(colors.black)
    dx += pdfmetrics.stringWidth(tag, "Helvetica-Bold", 9) + 6
    c.setFont("Helvetica", 9)
    tail = f"— {evidence or 'Not found in profile'}"
    lines = _wrap_text(tail, 545 - dx, "Helvetica", 9)
    c.drawString(dx, y, lines[0] if lines else tail[:70])
    y -= 13
    for extra in lines[1:2]:
        c.drawString(x + 12, y, extra)
        y -= 13
    return y


def _derive_years(profile: dict[str, Any]) -> str:
    years = profile.get("years_of_experience")
    if years is not None:
        return str(years)
    work_exp = profile.get("work_experience") or []
    if isinstance(work_exp, list) and work_exp:
        return str(len(work_exp))
    return "Not specified"


def _parse_project_name(evidence: str) -> str:
    txt = str(evidence or "")
    m = re.search(r"Found in\s+(.+?)\s+[—-]", txt)
    if m:
        return m.group(1).strip()
    m = re.search(r"in\s+([A-Za-z0-9_.-]+)\s+project", txt, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return "Relevant project"


def _gap_tip(skill: str) -> str:
    s = str(skill).lower()
    if any(k in s for k in ["sql", "database", "postgres", "mysql", "mongodb"]):
        return "Review JOIN types, indexes, and query optimization."
    if any(k in s for k in ["aws", "cloud", "gcp", "azure"]):
        return "Review EC2, S3, Lambda basics and IAM concepts."
    if "docker" in s:
        return "Review Dockerfile, docker-compose, and container networking."
    if "kafka" in s:
        return "Review topics, partitions, consumer groups, and offsets."
    if "spark" in s:
        return "Review RDD vs DataFrame, transformations vs actions."
    if "react" in s:
        return "Review hooks, state management, and component lifecycle."
    return "Review core concepts and be ready to discuss your learning plan."


def _humanize_work_auth(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if not raw:
        return "Not specified"
    mapping = {
        "need_sponsorship": "Needs sponsorship",
        "us_citizen": "US citizen",
        "green_card": "Green card",
        "h1b": "H1B",
        "opt": "OPT",
        "eu_citizen": "EU citizen",
        "other": "Other",
    }
    if raw in mapping:
        return mapping[raw]
    return raw.replace("_", " ").capitalize()


@router.get("")
async def list_matches(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    _require_seeker(current_user)
    supa = get_supabase_admin()
    rows = (
        supa.table("matches")
        .select("*")
        .eq("user_id", current_user["id"])
        .order("created_at", desc=True)
        .execute()
        .data
    )
    return [{**row, "candidate_brief_url": f"/api/matches/{row.get('id')}/candidate-brief/pdf"} for row in (rows or [])]


@router.get("/recent")
async def recent_matches(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    _require_seeker(current_user)
    supa = get_supabase_admin()
    rows = (
        supa.table("matches")
        .select("*")
        .eq("user_id", current_user["id"])
        .order("created_at", desc=True)
        .limit(5)
        .execute()
        .data
    )
    return [{**row, "candidate_brief_url": f"/api/matches/{row.get('id')}/candidate-brief/pdf"} for row in (rows or [])]


@router.get("/{match_id}/recruiter-brief")
async def recruiter_brief(match_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    match = supa.table("matches").select("*").eq("id", match_id).single().execute().data
    if not match:
        raise HTTPException(404, "Match not found")
    job = (
        supa.table("jobs")
        .select("id,posted_by")
        .eq("id", match.get("job_id"))
        .single()
        .execute()
        .data
    )
    if not job or job.get("posted_by") != current_user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized for this match")
    brief = match.get("recruiter_brief")
    if brief is None:
        raise HTTPException(status_code=404, detail="Brief not yet generated")
    return brief


@router.get("/{match_id}/candidate-brief")
async def candidate_brief(match_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_seeker(current_user)
    supa = get_supabase_admin()
    match = supa.table("matches").select("*").eq("id", match_id).single().execute().data
    if not match:
        raise HTTPException(404, "Match not found")
    if match.get("user_id") != current_user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized for this match")
    brief = match.get("candidate_brief")
    if brief is None:
        raise HTTPException(status_code=404, detail="Brief not yet generated")
    return brief


@router.get("/{match_id}/recruiter-brief/pdf")
async def recruiter_brief_pdf(
    match_id: str, current_user: dict[str, Any] = Depends(get_current_user)
) -> StreamingResponse:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    match = supa.table("matches").select("*").eq("id", match_id).single().execute().data
    if not match:
        raise HTTPException(404, "Match not found")
    job = (
        supa.table("jobs")
        .select("id,title,posted_by,company_id")
        .eq("id", match.get("job_id"))
        .single()
        .execute()
        .data
    )
    if not job or job.get("posted_by") != current_user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized for this match")
    brief = match.get("recruiter_brief") if isinstance(match.get("recruiter_brief"), dict) else {}
    user_rows = (
        supa.table("users")
        .select("*")
        .eq("id", match.get("user_id"))
        .limit(1)
        .execute()
        .data
    )
    profile_rows = (
        supa.table("profiles")
        .select("*, work_experience")
        .eq("user_id", match.get("user_id"))
        .limit(1)
        .execute()
        .data
    )
    chunks_rows = (
        supa.table("profile_chunks")
        .select("project_name,tech_stack,skills_demonstrated,source,achievement_bullets")
        .eq("user_id", match.get("user_id"))
        .order("created_at", desc=True)
        .limit(12)
        .execute()
        .data
    )
    profile = profile_rows[0] if profile_rows else {}
    user_row = user_rows[0] if user_rows else {}
    user_id = str(match.get("user_id") or "")
    candidate_email = str(user_row.get("email") or "")
    candidate_name = (
        NAME_OVERRIDES.get(user_id)
        or _normalize_name_candidate(profile.get("name"))
        or _normalize_name_candidate(profile.get("full_name"))
        or _normalize_name_candidate(user_row.get("name"))
        or _fetch_auth_metadata_name(supa, user_id)
        or _derive_candidate_name_from_email(candidate_email, user_id)
    )
    job_title = str(job.get("title", "Software Engineer"))
    strong_skills = [
        str(item.get("skill", "")).strip()
        for item in (match.get("skill_evidence") or [])
        if isinstance(item, dict) and str(item.get("rating", "")).lower() == "strong"
    ][:3]
    summary = (
        f"Strong evidence of {', '.join(strong_skills)} makes this candidate a fit for the {job_title} role. "
        f"{len(strong_skills)} of {max(len(match.get('skill_evidence') or []), 1)} required skills verified via GitHub."
        if strong_skills
        else f"Candidate has partial evidence for the {job_title} role. Probe gap skills in interview."
    )
    y_questions = match.get("suggested_interview_questions") or _build_gap_questions(match.get("gaps") or [])

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 20
    y = _draw_header_bar(
        c,
        width,
        y,
        candidate_name,
        [
            f"Candidate for: {job_title}",
            f"Match Score: {match.get('final_score', 0)} | Band: {str(match.get('band', '')).upper()} | Bias Risk: {str(match.get('bias_risk', 'low')).upper()}",
        ],
        "#0e7490",
    )

    y = _draw_section_title(c, 32, y, "Why Shortlisted", "#0e7490")
    y = _draw_text_lines(c, summary, 32, y, 515)
    y -= 6

    y = _draw_section_title(c, 32, y, "Skills Match", "#0e7490")
    for row in (match.get("skill_evidence") or []):
        y = _draw_skill_line(
            c,
            32,
            y,
            str(row.get("skill", "")),
            str(row.get("rating", "")),
            str(row.get("evidence_text") or row.get("evidence") or "Not found in profile"),
        )
        if y < 80:
            c.showPage()
            y = height - 40

    y -= 4
    y = _draw_section_title(c, 32, y, "Work Experience", "#0e7490")
    work_experience = profile.get("work_experience") or []
    if isinstance(work_experience, list) and work_experience:
        for item in work_experience[:6]:
            company = str((item or {}).get("company", "Company"))
            role = str((item or {}).get("role", "Role"))
            start = str((item or {}).get("start_date", ""))
            end = str((item or {}).get("end_date", ""))
            c.setFont("Helvetica-Bold", 9)
            c.drawString(32, y, f"{company} | {role}"[:72])
            c.setFont("Helvetica", 9)
            c.setFillColor(colors.HexColor("#555555"))
            c.drawRightString(545, y, f"{start} — {end}".strip(" —"))
            c.setFillColor(colors.black)
            y -= 13
            bullets = (item or {}).get("achievement_bullets") or []
            if isinstance(bullets, list) and bullets:
                for b in bullets[:2]:
                    y = _draw_text_lines(c, f"• {b}", 44, y, 500)
            else:
                y = _draw_text_lines(c, "• Work details not provided", 44, y, 500)
            y -= 3
            if y < 80:
                c.showPage()
                y = height - 40
    else:
        y = _draw_text_lines(c, "Work experience not provided", 32, y, 515)
    y -= 4

    y = _draw_section_title(c, 32, y, "Experience & Education", "#0e7490")
    edu_level = str(profile.get("education_level") or "").strip()
    edu_field = str(profile.get("education_field") or "").strip()
    edu = " ".join(part for part in [edu_level, edu_field] if part).strip() or "Not specified"
    lines = [
        f"• Years of experience: {_derive_years(profile)}",
        f"• Education: {edu}",
        f"• Work authorization: {_humanize_work_auth(profile.get('work_authorization'))}",
    ]
    for ln in lines:
        y = _draw_text_lines(c, ln, 32, y, 515)
    y -= 4

    y = _draw_section_title(c, 32, y, "Relevant Experience & Projects", "#0e7490")
    chunks = chunks_rows or []
    if chunks:
        for chunk in chunks[:6]:
            pname = str(chunk.get("project_name", "Project"))
            stack = ", ".join([str(t) for t in (chunk.get("tech_stack") or [])][:8]) or "Tech stack not provided"
            y = _draw_text_lines(c, f"{pname} | {stack}", 32, y, 515, font="Helvetica-Bold")
            if y < 80:
                c.showPage()
                y = height - 40
    else:
        y = _draw_text_lines(c, "No parsed project chunks available.", 32, y, 515)
    y -= 4

    y = _draw_section_title(c, 32, y, "Things To Probe In Interview", "#0e7490")
    gaps = match.get("gaps") or []
    for gap in gaps:
        y = _draw_text_lines(c, f"• {gap} — Not found in profile. Probe this area during interview.", 32, y, 515)
    for q in y_questions[:6]:
        y = _draw_text_lines(c, f"• {q}", 32, y, 515)
        if y < 80:
            c.showPage()
            y = height - 40

    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#666666"))
    c.drawCentredString(width / 2, 24, "Generated by TrustHire AI · Confidential · For internal hiring use only")
    c.save()
    headers = {"Content-Disposition": f"inline; filename=recruiter_brief_{match_id}.pdf"}
    return StreamingResponse(BytesIO(buf.getvalue()), media_type="application/pdf", headers=headers)


@router.get("/{match_id}/candidate-brief/pdf")
async def candidate_brief_pdf(
    match_id: str, current_user: dict[str, Any] = Depends(get_current_user)
) -> StreamingResponse:
    _require_seeker(current_user)
    supa = get_supabase_admin()
    match = supa.table("matches").select("*").eq("id", match_id).single().execute().data
    if not match:
        raise HTTPException(404, "Match not found")
    if match.get("user_id") != current_user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized for this match")
    brief = match.get("candidate_brief") if isinstance(match.get("candidate_brief"), dict) else {}
    job = (
        supa.table("jobs")
        .select("id,title,company_id")
        .eq("id", match.get("job_id"))
        .single()
        .execute()
        .data
    )
    if not brief:
        brief = _build_candidate_brief_fallback(match, str(job.get("title", "Software Engineer") if job else "Software Engineer"))
    profile_rows = (
        supa.table("profiles")
        .select("*, work_experience")
        .eq("user_id", match.get("user_id"))
        .limit(1)
        .execute()
        .data
    )
    user_rows = (
        supa.table("users")
        .select("*")
        .eq("id", match.get("user_id"))
        .limit(1)
        .execute()
        .data
    )
    chunks_rows = (
        supa.table("profile_chunks")
        .select("project_name,tech_stack,skills_demonstrated,source,achievement_bullets")
        .eq("user_id", match.get("user_id"))
        .order("created_at", desc=True)
        .limit(12)
        .execute()
        .data
    )
    company_name = ""
    if job and job.get("company_id"):
        company_rows = (
            supa.table("companies")
            .select("name")
            .eq("id", job["company_id"])
            .limit(1)
            .execute()
            .data
        )
        company_name = company_rows[0].get("name", "") if company_rows else ""
    profile = profile_rows[0] if profile_rows else {}
    user = user_rows[0] if user_rows else {}
    user_id = str(match.get("user_id") or "")
    candidate_name = (
        NAME_OVERRIDES.get(user_id)
        or _normalize_name_candidate(profile.get("name"))
        or _normalize_name_candidate(profile.get("full_name"))
        or _normalize_name_candidate(user.get("name"))
        or _fetch_auth_metadata_name(supa, user_id)
        or _derive_candidate_name_from_email(str(user.get("email", "")), user_id)
    )
    job_title = str(job.get("title", "Software Engineer") if job else "Software Engineer")
    header_title = "Your Interview Prep Guide"
    subtitle = f"{job_title} · Match Score: {match.get('final_score', 0)} · {str(match.get('band', '')).upper()}"

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 20
    y = _draw_header_bar(c, width, y, header_title, [subtitle], "#06b6d4")

    y = _draw_section_title(c, 32, y, "Your Matched Profile", "#06b6d4")
    matched_projects_count = len(chunks_rows or [])
    y = _draw_text_lines(
        c,
        f"You were matched based on {matched_projects_count} GitHub projects. Here is exactly what the recruiter saw about you.",
        32,
        y,
        515,
    )
    rec = str(match.get("hire_recommendation", "")).lower()
    rec_text = (
        "You are a strong match for this role." if rec == "strong" else
        "You are a moderate match. Review the gaps below before your interview." if rec == "moderate" else
        "You were matched but have gaps. Prepare thoroughly."
    )
    y = _draw_text_lines(c, rec_text, 32, y, 515)
    y -= 4

    y = _draw_section_title(c, 32, y, "Projects That Got You This Interview", "#06b6d4")
    skill_evidence = match.get("skill_evidence") or []
    strong_medium = [
        item for item in skill_evidence
        if isinstance(item, dict) and str(item.get("rating", "")).lower() in {"strong", "medium"}
    ]
    for item in strong_medium[:6]:
        if y < 130:
            c.showPage()
            y = height - 40
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.setLineWidth(0.8)
        c.rect(32, y - 56, 515, 52, stroke=1, fill=0)
        evidence = str(item.get("evidence_text") or item.get("evidence") or "")
        project_name = _parse_project_name(evidence)
        y1 = y - 14
        c.setFont("Helvetica-Bold", 9)
        c.drawString(38, y1, f"Project: {project_name}"[:88])
        y1 -= 12
        c.setFont("Helvetica", 9)
        c.drawString(38, y1, f"Why it matters: {evidence[:80]}")
        y1 -= 12
        c.drawString(38, y1, f"Skill demonstrated: {item.get('skill', '')}")
        y1 -= 12
        c.drawString(38, y1, "Talk about this: Be ready to walk the interviewer through this project")
        y -= 64
    if not strong_medium:
        y = _draw_text_lines(c, "No strong/medium evidence items were found.", 32, y, 515)
    y -= 2

    y = _draw_section_title(c, 32, y, "Skill Gaps — Prepare These", "#d97706")
    gaps = [str(g) for g in (match.get("gaps") or []) if str(g).strip()]
    if gaps:
        for gap in gaps[:8]:
            y = _draw_text_lines(c, f"✗ {gap} — Not found in your GitHub profile", 32, y, 515)
            y = _draw_text_lines(
                c,
                f"→ What to say: I haven't used {gap} directly, but I have experience with related skills. I'm actively learning it.",
                44,
                y,
                500,
            )
            y = _draw_text_lines(c, f"→ Quick prep: {_gap_tip(gap)}", 44, y, 500)
            y -= 2
            if y < 90:
                c.showPage()
                y = height - 40
    else:
        y = _draw_text_lines(c, "No explicit gap skills were found. Focus on your strongest projects.", 32, y, 515)
    y -= 4

    y = _draw_section_title(c, 32, y, "Talking Points", "#06b6d4")
    talking_points = []
    for item in strong_medium[:4]:
        project_name = _parse_project_name(str(item.get("evidence_text") or item.get("evidence") or ""))
        skill = str(item.get("skill", "this skill"))
        problem_solved_text = str(item.get("problem_solved") or "").strip()
        if not problem_solved_text:
            ev = str(item.get("evidence_text") or item.get("evidence") or "").strip()
            if ev and "not found in profile" not in ev.lower():
                problem_solved_text = ev
        if not problem_solved_text:
            problem_solved_text = "delivered production work"
        talking_points.append(
            f"In my {project_name} project, I {problem_solved_text}. This directly applies because the role requires {skill}."
        )
    for tp in talking_points or ["Use your top project and quantify impact with metrics where possible."]:
        y = _draw_text_lines(c, f"• {tp}", 32, y, 515)
    y -= 4

    y = _draw_section_title(c, 32, y, "Questions You Will Likely Be Asked", "#06b6d4")
    qs = match.get("suggested_interview_questions") or _build_gap_questions(gaps)
    if not qs:
        qs = _build_gap_questions(gaps)
    for q in qs[:6]:
        y = _draw_text_lines(c, f"• {q}", 32, y, 515)
        tip = "Be honest about the gap. Show your learning plan." if "unproven" in q.lower() else "Walk through your specific project with numbers/impact."
        y = _draw_text_lines(c, f"  Tip: {tip}", 44, y, 500)
        if y < 90:
            c.showPage()
            y = height - 40
    y -= 4

    y = _draw_section_title(c, 32, y, "Your Skill Gap Roadmap", "#06b6d4")
    c.setStrokeColor(colors.HexColor("#06b6d4"))
    c.setLineWidth(2.2)
    c.line(32, y + 2, 32, y - 34)
    c.setLineWidth(0.5)
    y = _draw_text_lines(c, str(match.get("skill_gap_roadmap") or "No roadmap available."), 40, y, 507)

    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#555555"))
    c.drawCentredString(width / 2, 28, f"Prepared by TrustHire AI · Personalized for {candidate_name} · {job_title}")
    c.drawCentredString(width / 2, 16, "Your GitHub evidence is real — own it in the interview.")
    c.save()
    headers = {"Content-Disposition": f"inline; filename=interview_prep_{match_id}.pdf"}
    return StreamingResponse(BytesIO(buf.getvalue()), media_type="application/pdf", headers=headers)


@router.get("/{match_id}")
async def match_detail(match_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _ = current_user
    supa = get_supabase_admin()
    row = supa.table("matches").select("*").eq("id", match_id).single().execute().data
    if not row:
        raise HTTPException(404, "Match not found")
    return row


@router.get("/{match_id}/report")
async def match_report(match_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if current_user.get("role") not in {"seeker", "recruiter"}:
        raise HTTPException(status_code=403, detail="Unauthorized role")
    supa = get_supabase_admin()
    match = supa.table("matches").select("*").eq("id", match_id).single().execute().data
    if not match:
        raise HTTPException(404, "Match not found")

    if current_user.get("role") == "seeker" and match.get("user_id") != current_user.get("id"):
        raise HTTPException(status_code=403, detail="Not authorized for this match")

    if current_user.get("role") == "recruiter":
        job_guard = (
            supa.table("jobs")
            .select("id,posted_by")
            .eq("id", match.get("job_id"))
            .limit(1)
            .execute()
            .data
        )
        if not job_guard or job_guard[0].get("posted_by") != current_user.get("id"):
            raise HTTPException(status_code=403, detail="Not authorized for this match")

    job = None
    if match.get("job_id"):
        job_rows = (
            supa.table("jobs")
            .select("title,visa_sponsorship, work_auth_required")
            .eq("id", match["job_id"])
            .limit(1)
            .execute()
            .data
        )
        job = job_rows[0] if job_rows else {}
    profile = None
    if match.get("user_id"):
        profile_rows = (
            supa.table("profiles")
            .select("*")
            .eq("user_id", match["user_id"])
            .limit(1)
            .execute()
            .data
        )
        profile = profile_rows[0] if profile_rows else {}
    user_row = None
    if match.get("user_id"):
        user_rows = (
            supa.table("users")
            .select("*")
            .eq("id", match["user_id"])
            .limit(1)
            .execute()
            .data
        )
        user_row = user_rows[0] if user_rows else {}

    visa_sponsorship_available = bool((job or {}).get("visa_sponsorship", False))
    work_auth_required = (job or {}).get("work_auth_required", ["any"]) or ["any"]
    if not isinstance(work_auth_required, list):
        work_auth_required = ["any"]
    candidate_auth = str((profile or {}).get("work_authorization", "other"))
    if "any" in work_auth_required:
        if candidate_auth == "need_sponsorship" and not visa_sponsorship_available:
            work_auth_state = "ineligible"
        elif candidate_auth == "need_sponsorship":
            work_auth_state = "needs_sponsorship"
        else:
            work_auth_state = "eligible"
    else:
        if candidate_auth in work_auth_required:
            work_auth_state = "eligible"
        elif candidate_auth == "need_sponsorship" and visa_sponsorship_available:
            work_auth_state = "needs_sponsorship"
        else:
            work_auth_state = "ineligible"

    cards = match.get("explainability_cards", []) or []
    education_card = next((c for c in cards if isinstance(c, dict) and c.get("skill") == "Education"), None)
    experience_card = next((c for c in cards if isinstance(c, dict) and c.get("skill") == "Experience"), None)
    education_meets_requirement = bool(education_card and education_card.get("rating") in {"strong", "medium"})
    experience_meets_requirement = bool(experience_card and experience_card.get("rating") in {"strong", "medium"})
    gaps = match.get("gaps", []) or []
    user_id = str(match.get("user_id") or "")
    candidate_email = str((user_row or {}).get("email", ""))
    auth_metadata_name = _fetch_auth_metadata_name(supa, user_id) if user_id else None
    candidate_name = (
        NAME_OVERRIDES.get(user_id)
        or _normalize_name_candidate((profile or {}).get("name"))
        or _normalize_name_candidate((profile or {}).get("full_name"))
        or _normalize_name_candidate((user_row or {}).get("name"))
        or auth_metadata_name
        or _derive_candidate_name_from_email(candidate_email, user_id)
    )
    return {
        "match_id": match_id,
        "job_title": (job or {}).get("title"),
        "overall_score": match.get("overall_score"),
        "final_score": match.get("final_score"),
        "band": match.get("band"),
        "skill_evidence": match.get("skill_evidence", []),
        "gaps": gaps,
        "bias_report": {"bias_risk": match.get("bias_risk"), "bias_penalty": match.get("bias_penalty")},
        "explainability_cards": match.get("explainability_cards", []),
        "candidate_name": candidate_name,
        "candidate_email": candidate_email,
        "github_url": (profile or {}).get("github_url"),
        "portfolio_url": (profile or {}).get("portfolio_url"),
        "work_experience": (profile or {}).get("work_experience", []),
        "eligibility": {
            "work_authorization": work_auth_state,
            "visa_sponsorship_available": visa_sponsorship_available,
            "education_meets_requirement": education_meets_requirement,
            "experience_meets_requirement": experience_meets_requirement,
        },
        "skill_gap_roadmap": match.get("skill_gap_roadmap"),
        "suggested_interview_questions": _build_gap_questions(gaps),
        "hire_recommendation": match.get("hire_recommendation"),
        "recruiter_brief_url": f"/api/matches/{match_id}/recruiter-brief/pdf",
        "candidate_brief_url": f"/api/matches/{match_id}/candidate-brief/pdf",
    }


@candidates_router.get("/{user_id}/profile")
async def candidate_profile(user_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    user_rows = (
        supa.table("users")
        .select("*")
        .eq("id", user_id)
        .limit(1)
        .execute()
        .data
    )
    if not user_rows:
        raise HTTPException(status_code=404, detail="Candidate user not found")
    profile_rows = (
        supa.table("profiles")
        .select("*")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
        .data
    )
    if not profile_rows:
        raise HTTPException(status_code=404, detail="Candidate profile not found")
    user = user_rows[0]
    profile = profile_rows[0]
    auth_metadata_name = _fetch_auth_metadata_name(supa, user_id)
    resolved_name = (
        NAME_OVERRIDES.get(user_id)
        or _normalize_name_candidate(profile.get("name"))
        or _normalize_name_candidate(profile.get("full_name"))
        or _normalize_name_candidate(user.get("name"))
        or auth_metadata_name
        or _derive_candidate_name_from_email(str(user.get("email", "")), user_id)
    )
    return {
        "user_id": user_id,
        "name": resolved_name,
        "email": user.get("email"),
        "headline": profile.get("headline"),
        "location": profile.get("location"),
        "github_url": profile.get("github_url"),
        "portfolio_url": profile.get("portfolio_url"),
        "skills": profile.get("skills", []),
        "work_experience": profile.get("work_experience", []),
        "open_to_work": profile.get("open_to_work", False),
        "last_synced_at": profile.get("last_synced_at"),
    }


_combined_router = APIRouter()
_combined_router.include_router(router)
_combined_router.include_router(candidates_router)
router = _combined_router
