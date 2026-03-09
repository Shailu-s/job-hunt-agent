"""
Stage 3.5: PDF Generation + GitHub upload

Generates PDFs matching Shailendra's resume format exactly, then pushes
them to GitHub so the Sheet gets a real clickable URL.

PDF format (from Shailendra_2.pdf):
  - Large bold name + title header
  - Bullet contact row
  - Summary paragraph
  - Key Achievements (bullets)
  - Technical Skills (bullets)
  - Experience (company/title/period + bullets)
  - Open-Source Contributions
  - Projects
  - Education

Cover letter format:
  - Date
  - Hiring Manager salutation
  - 3 paragraphs
  - Sign-off

GitHub: PDFs pushed to generated/pdfs/ in repo, raw URL stored in Sheet.
"""

import logging
import os
import re
import subprocess
from datetime import datetime, timezone

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
from reportlab.lib.enums import TA_LEFT, TA_CENTER

logger = logging.getLogger(__name__)

PDF_DIR = os.path.join("generated", "pdfs")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_name(text: str) -> str:
    text = (text or "").lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"\s+", "_", text)
    return text[:35]


def _esc(text: str) -> str:
    """Escape XML special chars for ReportLab Paragraph."""
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _style(base, **kwargs):
    """Clone a style with overrides."""
    s = ParagraphStyle(base.name + "_custom", parent=base)
    for k, v in kwargs.items():
        setattr(s, k, v)
    return s


# ---------------------------------------------------------------------------
# Cover Letter PDF  (clean, minimal)
# ---------------------------------------------------------------------------

def _build_cover_letter_pdf(path: str, job: dict, cover_text: str, profile: dict):
    doc = SimpleDocTemplate(
        path, pagesize=letter,
        leftMargin=1.1*inch, rightMargin=1.1*inch,
        topMargin=1.0*inch, bottomMargin=0.9*inch,
    )
    styles = getSampleStyleSheet()
    today = datetime.now(timezone.utc).strftime("%B %d, %Y")

    name_style = ParagraphStyle("cl_name", fontSize=15, fontName="Helvetica-Bold",
                                 leading=18, spaceAfter=2)
    contact_style = ParagraphStyle("cl_contact", fontSize=9, leading=13,
                                    textColor=colors.HexColor("#444444"), spaceAfter=10)
    date_style = ParagraphStyle("cl_date", fontSize=10, leading=14, spaceAfter=14)
    body_style = ParagraphStyle("cl_body", fontSize=10.5, leading=16, spaceAfter=10)
    sign_style = ParagraphStyle("cl_sign", fontSize=10.5, leading=16, spaceAfter=4)
    meta_style = ParagraphStyle("cl_meta", fontSize=8, leading=11,
                                 textColor=colors.HexColor("#aaaaaa"), alignment=TA_CENTER)

    contact = profile.get("resume_bullets", {}).get("contact", {})
    contact_parts = [
        contact.get("location", ""),
        contact.get("github", ""),
        contact.get("linkedin", ""),
    ]
    contact_line = "  ▪  ".join(p for p in contact_parts if p)

    story = []
    story.append(Paragraph(_esc(profile.get("name", "")), name_style))
    story.append(Paragraph(_esc(contact_line), contact_style))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#cccccc")))
    story.append(Spacer(1, 0.15*inch))
    story.append(Paragraph(today, date_style))

    for para in cover_text.split("\n\n"):
        para = para.strip()
        if not para:
            continue
        escaped = _esc(para).replace("\n", "<br/>")
        story.append(Paragraph(escaped, body_style))

    story.append(Spacer(1, 0.15*inch))
    story.append(Paragraph("Sincerely,", sign_style))
    story.append(Paragraph(_esc(profile.get("name", "")), sign_style))

    story.append(Spacer(1, 0.25*inch))
    story.append(HRFlowable(width="100%", thickness=0.4, color=colors.HexColor("#dddddd")))
    story.append(Spacer(1, 0.05*inch))
    story.append(Paragraph(
        f"Application: {_esc(job.get('title',''))} @ {_esc(job.get('company',''))}  |  {today}",
        meta_style
    ))

    doc.build(story)


# ---------------------------------------------------------------------------
# Resume PDF  (matches Shailendra_2.pdf format exactly)
# ---------------------------------------------------------------------------

def _build_resume_from_profile(path: str, job: dict, resume_text: str, profile: dict):
    """
    Build resume PDF using profile.json as the structure base,
    but with bullets rewritten by AI (resume_text from generate_docs stage).
    Falls back to plain text parse if profile bullets unavailable.
    """
    rb = profile.get("resume_bullets", {})

    # Parse AI-rewritten resume_text to extract tailored summary + bullets per job
    tailored = _parse_ai_resume(resume_text)

    doc = SimpleDocTemplate(
        path, pagesize=letter,
        leftMargin=0.8*inch, rightMargin=0.8*inch,
        topMargin=0.75*inch, bottomMargin=0.7*inch,
    )
    styles = getSampleStyleSheet()

    # --- Style definitions matching Shailendra_2.pdf ---
    name_style = ParagraphStyle("r_name", fontSize=20, fontName="Helvetica-Bold",
                                 leading=24, spaceAfter=1)
    title_style = ParagraphStyle("r_title", fontSize=11, fontName="Helvetica",
                                  leading=14, spaceAfter=4, textColor=colors.HexColor("#333333"))
    contact_style = ParagraphStyle("r_contact", fontSize=9, fontName="Helvetica-Bold",
                                    leading=13, spaceAfter=10, textColor=colors.HexColor("#222222"))
    summary_style = ParagraphStyle("r_summary", fontSize=10, leading=15,
                                    spaceAfter=12)
    section_style = ParagraphStyle("r_section", fontSize=11, fontName="Helvetica-Bold",
                                    leading=14, spaceBefore=8, spaceAfter=4,
                                    textColor=colors.HexColor("#000000"))
    job_header_style = ParagraphStyle("r_jobheader", fontSize=10, fontName="Helvetica-Bold",
                                       leading=14, spaceAfter=1)
    bullet_style = ParagraphStyle("r_bullet", fontSize=9.5, leading=14,
                                   leftIndent=14, spaceAfter=2)
    skills_label_style = ParagraphStyle("r_skillslabel", fontSize=9.5, leading=14,
                                         leftIndent=14, spaceAfter=2)

    contact = rb.get("contact", {})
    contact_parts = ["Email", "Github", "LinkedIn", "Twitter", "Telegram",
                     contact.get("location", "Bangalore, India (5:30 UTC)")]
    contact_line = "  ▪  ".join(contact_parts)

    story = []

    # --- Header: Name | Title ---
    story.append(Paragraph(
        f'<b>{_esc(profile.get("name", ""))}</b> | '
        f'{_esc(profile.get("current_title", ""))}',
        name_style
    ))
    story.append(Paragraph(_esc(contact_line), contact_style))
    story.append(Spacer(1, 0.02*inch))

    # --- Summary (tailored by AI or from profile) ---
    summary = tailored.get("summary") or profile.get("summary", "")
    if summary:
        story.append(Paragraph(_esc(summary), summary_style))

    # --- Key Achievements ---
    achievements = tailored.get("achievements") or _default_achievements(rb)
    if achievements:
        story.append(Paragraph("Key Achievements", section_style))
        for bullet in achievements:
            story.append(Paragraph("● " + _esc(bullet), bullet_style))
        story.append(Spacer(1, 0.04*inch))

    # --- Technical Skills ---
    story.append(Paragraph("Technical Skills", section_style))
    skills_sections = [
        ("Programming Languages", "Golang (Expert, 5+ years), Solidity (5+ years), TypeScript, Python, Rust (tooling)."),
        ("Backend & Infrastructure", "gRPC, REST, high-concurrency Go (goroutines, channels), Docker, Kubernetes, AWS (Lambda, EC2), PostgreSQL; go-ethereum, EVM event indexing, reorg handling, config-driven pipelines."),
        ("Observability & Reliability", "Prometheus, Grafana, custom metrics, alerting, structured logging, health checks, disaster recovery."),
    ]
    # If tailored skills exist from AI, use those sections
    tailored_skills = tailored.get("skills_sections")
    if tailored_skills:
        skills_sections = tailored_skills
    for label, val in skills_sections:
        story.append(Paragraph(f"<b>● {_esc(label)}:</b>  {_esc(val)}", skills_label_style))
    story.append(Spacer(1, 0.04*inch))

    # --- Experience ---
    story.append(Paragraph("Experience", section_style))
    experience = rb.get("experience", [])
    tailored_exp = tailored.get("experience", {})

    for exp in experience:
        company = exp.get("company", "")
        title = exp.get("title", "")
        period = exp.get("period", "")
        story.append(Paragraph(
            f'<b>{_esc(company)}</b> | {_esc(title)} | {_esc(period)}',
            job_header_style
        ))
        bullets = tailored_exp.get(company) or exp.get("bullets", [])
        for b in bullets:
            story.append(Paragraph("● " + _esc(b), bullet_style))
        story.append(Spacer(1, 0.04*inch))

    # --- Open-Source Contributions ---
    oss = rb.get("open_source", [])
    if oss:
        story.append(Paragraph("Open-Source Contributions", section_style))
        for item in oss:
            story.append(Paragraph("● " + _esc(item), bullet_style))
        story.append(Spacer(1, 0.04*inch))

    # --- Projects ---
    projects = rb.get("projects", [])
    if projects:
        story.append(Paragraph("Projects", section_style))
        for p in projects:
            story.append(Paragraph("● " + _esc(p), bullet_style))
        story.append(Spacer(1, 0.04*inch))

    # --- Education ---
    education = rb.get("education", [])
    if education:
        story.append(Paragraph("Education", section_style))
        for e in education:
            story.append(Paragraph("● " + _esc(e), bullet_style))

    # Footer
    story.append(Spacer(1, 0.15*inch))
    story.append(HRFlowable(width="100%", thickness=0.4, color=colors.HexColor("#cccccc")))
    today = datetime.now(timezone.utc).strftime("%B %d, %Y")
    meta = ParagraphStyle("r_meta", fontSize=8, leading=11,
                           textColor=colors.HexColor("#aaaaaa"), alignment=TA_CENTER)
    story.append(Paragraph(
        f"Tailored for: {_esc(job.get('title',''))} @ {_esc(job.get('company',''))}  |  {today}",
        meta
    ))

    doc.build(story)


def _default_achievements(rb: dict) -> list[str]:
    """Pull top 3 bullets across experiences as default key achievements."""
    achievements = []
    for exp in rb.get("experience", [])[:2]:
        bullets = exp.get("bullets", [])
        if bullets:
            achievements.append(bullets[0])
    projects = rb.get("projects", [])
    if projects:
        achievements.append(projects[0])
    return achievements[:3]


def _parse_ai_resume(resume_text: str) -> dict:
    """
    Parse AI-generated resume text to extract:
      - summary
      - achievements (Key Achievements bullets)
      - experience: {company: [bullets]}
      - skills_sections: [(label, value)]
    Returns dict with whatever could be parsed; caller falls back to profile.json for missing parts.
    """
    result = {"summary": "", "achievements": [], "experience": {}, "skills_sections": []}
    if not resume_text:
        return result

    lines = resume_text.split("\n")
    current_section = None
    current_company = None
    summary_lines = []
    in_summary = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            in_summary = False
            continue

        upper = stripped.upper()

        # Detect section headers
        if upper in ("SUMMARY", "PROFESSIONAL SUMMARY"):
            current_section = "summary"
            in_summary = True
            continue
        if upper in ("KEY ACHIEVEMENTS", "ACHIEVEMENTS"):
            current_section = "achievements"
            in_summary = False
            continue
        if upper in ("TECHNICAL SKILLS", "SKILLS"):
            current_section = "skills"
            in_summary = False
            continue
        if upper == "EXPERIENCE":
            current_section = "experience"
            in_summary = False
            continue
        if upper in ("OPEN-SOURCE CONTRIBUTIONS", "OPEN SOURCE", "PROJECTS", "EDUCATION"):
            current_section = None
            in_summary = False
            continue

        # Collect content
        if current_section == "summary":
            summary_lines.append(stripped)
        elif current_section == "achievements":
            if stripped.startswith(("- ", "● ", "• ")):
                result["achievements"].append(stripped[2:].strip())
        elif current_section == "experience":
            # Detect job header: contains @ or company name patterns
            if " @ " in stripped or ("|" in stripped and re.search(r'20\d\d', stripped)):
                # Extract company from "Title @ Company" or "Company | Title | Period"
                if " @ " in stripped:
                    current_company = stripped.split(" @ ")[-1].split("|")[0].strip()
                elif "|" in stripped:
                    current_company = stripped.split("|")[0].strip()
                if current_company and current_company not in result["experience"]:
                    result["experience"][current_company] = []
            elif current_company and stripped.startswith(("- ", "● ", "• ")):
                result["experience"][current_company].append(stripped[2:].strip())

    result["summary"] = " ".join(summary_lines).strip()
    return result


# ---------------------------------------------------------------------------
# GitHub upload
# ---------------------------------------------------------------------------

def _get_github_raw_url(local_path: str) -> str | None:
    """
    Commit and push the PDF to GitHub, return raw URL.
    Assumes git repo is already initialised and remote is set.
    """
    try:
        repo_root = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"], stderr=subprocess.DEVNULL
        ).decode().strip()

        rel_path = os.path.relpath(local_path, repo_root)

        subprocess.run(["git", "add", local_path], cwd=repo_root, check=True,
                       capture_output=True)

        # Check if there's actually something staged
        status = subprocess.check_output(
            ["git", "diff", "--cached", "--name-only"], cwd=repo_root
        ).decode().strip()

        if not status:
            # Already committed — just compute URL
            pass
        else:
            subprocess.run(
                ["git", "commit", "-m", f"add pdf: {os.path.basename(local_path)}"],
                cwd=repo_root, check=True, capture_output=True
            )
            subprocess.run(["git", "push"], cwd=repo_root, check=True, capture_output=True)

        # Get remote URL to build raw link
        remote = subprocess.check_output(
            ["git", "remote", "get-url", "origin"], cwd=repo_root
        ).decode().strip()

        # Convert SSH or HTTPS remote to raw URL
        # git@github.com:user/repo.git  or  https://github.com/user/repo.git
        remote = re.sub(r"\.git$", "", remote)
        if remote.startswith("git@github.com:"):
            user_repo = remote.replace("git@github.com:", "")
        elif "github.com/" in remote:
            user_repo = remote.split("github.com/")[-1]
        else:
            return None

        branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_root
        ).decode().strip()

        raw_url = f"https://raw.githubusercontent.com/{user_repo}/{branch}/{rel_path}"
        return raw_url

    except Exception as e:
        logger.warning("GitHub upload failed for %s: %s", local_path, e)
        return None


# ---------------------------------------------------------------------------
# Public API  (same signature as before — agent.py calls this unchanged)
# ---------------------------------------------------------------------------

def publish_docs_to_google(
    jobs: list[dict],
    credentials_path: str = "credentials.json",  # kept for API compat
    profile: dict | None = None,
) -> int:
    """
    Generate PDFs for cover letters and resumes, push to GitHub,
    store clickable raw GitHub URLs on each job dict.
    Returns number of jobs for which at least one PDF was created.
    """
    if not jobs:
        return 0

    os.makedirs(PDF_DIR, exist_ok=True)
    created = 0

    # Check if git repo exists
    has_git = os.path.exists(".git")

    for job in jobs:
        company = _safe_name(job.get("company", "company"))
        title_slug = _safe_name(job.get("title", "role"))
        made_any = False

        cover_text = (job.get("cover_letter") or "").strip()
        resume_text = (job.get("resume") or "").strip()

        if cover_text:
            try:
                pdf_path = os.path.join(PDF_DIR, f"cover_{company}_{title_slug}.pdf")
                _build_cover_letter_pdf(pdf_path, job, cover_text, profile or {})
                if has_git:
                    url = _get_github_raw_url(os.path.abspath(pdf_path))
                    job["cover_letter_doc_url"] = url or f"file://{os.path.abspath(pdf_path)}"
                else:
                    job["cover_letter_doc_url"] = f"file://{os.path.abspath(pdf_path)}"
                logger.info("  Cover PDF: %s", pdf_path)
                made_any = True
            except Exception as e:
                logger.error("Cover PDF failed for '%s': %s", job.get("title"), e)

        if resume_text:
            try:
                pdf_path = os.path.join(PDF_DIR, f"resume_{company}_{title_slug}.pdf")
                _build_resume_from_profile(pdf_path, job, resume_text, profile or {})
                if has_git:
                    url = _get_github_raw_url(os.path.abspath(pdf_path))
                    job["resume_doc_url"] = url or f"file://{os.path.abspath(pdf_path)}"
                else:
                    job["resume_doc_url"] = f"file://{os.path.abspath(pdf_path)}"
                logger.info("  Resume PDF: %s", pdf_path)
                made_any = True
            except Exception as e:
                logger.error("Resume PDF failed for '%s': %s", job.get("title"), e)

        if made_any:
            created += 1

    logger.info("PDFs generated for %d jobs → %s", created, os.path.abspath(PDF_DIR))
    return created
