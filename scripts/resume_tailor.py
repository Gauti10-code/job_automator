"""
job_search_automation/scripts/resume_tailor.py
Uses Claude API to rewrite the base resume for each job, then generates a PDF.
"""
import os
import json
import logging
import textwrap
from pathlib import Path

#reportlab-> python library that builds PDFs programmatically, that's what generates the resume PDF
import anthropic
import psycopg2
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib import colors

from dotenv import load_dotenv
load_dotenv()

log = logging.getLogger(__name__)

DB_URL   = os.getenv("JOB_SEARCH_DB_URL", "postgresql://eden:password@localhost:5432/job_search")
OUT_DIR  = Path(os.getenv("RESUME_OUTPUT_DIR", "output/resumes"))
OUT_DIR.mkdir(parents=True, exist_ok=True)

# ── your base resume — edit this ──────────────────────────────────────────────
BASE_RESUME = """
NAME: Gautam Prakash Singh
TITLE: Data Analyst & Engineer
CONTACT: Mumbai • +91-7985374282 • gautams106@gmail.com • LinkedIn: https://www.linkedin.com/in/gautam-prakash-singh-689128276/ • GitHub: https://github.com/Gauti10-code

SUMMARY:
Data Analyst & Engineer with 1.5+ years of experience building production-grade data systems in FMCG and e-commerce domains. Proficient in Python, SQL, Power BI, Apache Airflow, Kafka, and dbt — with hands-on experience delivering ETL pipelines, ML models, and GenAI-powered analytics tools in live enterprise environments. Seeking Data Engineer / Data Analyst roles at product-driven companies.

SKILLS:
Languages & Tools: Python, SQL (PostgreSQL, MySQL), Power BI, Tableau, Excel, FastAPI, SQLAlchemy, Streamlit
ML/AI: scikit-learn, XGBoost, LangChain, Generative AI, Prompt Engineering, OpenAI API
Other: Pandas, NumPy, Apache Airflow, Kafka, dbt, ETL/ELT Pipelines

EXPERIENCE:
Business Analyst — Parag Milk Foods Pvt. Ltd. | Mumbai | Feb 2025 – Present
- Designed and deployed Power BI KPI dashboards for Liquid Milk & Fresh divisions, reducing manual reporting effort by ~40% across 5+ departments.
- Architected a bidirectional ETL integration pipeline connecting SAP, Field Assist, and Darwinbox using Apache Airflow — automating 16 data flows including SKU master, distributor master, pricing schemes, and inventory sync.
- Configured Python middleware with PostgreSQL staging and SFTP-based file transfer from SAP; provisioned 4 production DAGs using PythonOperator, SFTPSensor, and XCom.
- Delivered an internal IT Support Ticketing System (FastAPI, Python, MySQL) automating issue tracking across 200+ daily requests, cutting resolution turnaround by ~30%.
- Automated daily route planning using Python and OpenAI API with Prompt Engineering, saving field operations teams 1-2 hours per day.
- Launched an Order-Taking SFA application (Python, MySQL) adopted by the Fresh Division sales team.

PROJECTS:
1. Text-to-SQL Analytics Dashboard — GPT-4o, LangChain LCEL, FastAPI, SQLAlchemy, Streamlit; NLP query parsing with query history for non-technical users. GitHub: https://github.com/Gauti10-code
2. Real-Time E-Commerce Analytics Pipeline — Kafka (Docker) streaming 415K+ events, 4-layer dbt stack (10 models), 2 Airflow DAGs, Power BI + Tableau dashboards. 100K+ orders (Olist dataset). GitHub: https://github.com/Gauti10-code/ecommerce-pipeline
3. FMCG Distributor Churn Prediction — 13 classifiers, ROC-AUC 0.804 (Stochastic GB), SHAP explainability, RFM feature engineering. GitHub: https://github.com/Gauti10-code/fmcg_churned

SKILLS:
Languages: Python, SQL
Data Engineering: Apache Airflow, Apache Kafka, dbt, ETL/ELT, PostgreSQL, MySQL, SQL Server
ML/Analytics: scikit-learn, pandas, XGBoost, LightGBM, SHAP, Power BI, DAX, Tableau
APIs/Backend: FastAPI, LangChain, OpenAI API, SQLAlchemy, REST APIs
Domain: FMCG, SAP SD/FI, SFA/DMS (Field Assist, Bizom), Distributor Operations

EDUCATION:
B.E. — Manipal University | 2024 | CGPA: 8.38/10
Certifications: Google Advanced Data Analytics (Coursera), Scaler Academy (95th percentile), ML Bootcamp Udemy
"""
# ──────────────────────────────────────────────────────────────────────────────
TAILOR_PROMPT = """You are a professional resume writer specialising in Data Engineering and Data Analytics roles at Indian product/tech companies.

I will give you:
1. My base resume
2. A job description

Your task: Rewrite my resume to maximise ATS match and keyword alignment with this JD. Rules:
- Keep ALL facts true — do not invent experience or skills I don't have
- NEVER add technologies, tools or skills not present in the base resume
- NEVER change the TITLE line — always keep it as "Data Analyst & Engineer"
- Reorder and rephrase bullet points to front-load keywords from the JD
- Adjust the summary to mirror the JD's language exactly
- Keep the same section structure: Summary, Experience, Projects, Skills, Education
- Output ONLY the tailored resume text, no commentary, no markdown fences

BASE RESUME:
{base_resume}

JOB DESCRIPTION:
{job_description}

COMPANY: {company}
ROLE: {title}
"""

def tailor_resume(title: str, company: str, description: str) -> str:
    """Call OpenAI API to tailor the resume for a specific JD."""
    from openai import OpenAI
    from dotenv import load_dotenv
    load_dotenv()
    client = OpenAI()  # reads OPENAI_API_KEY from env

    prompt = TAILOR_PROMPT.format(
        base_resume=BASE_RESUME,
        job_description=description[:3000],
        company=company,
        title=title,
    )

    response = client.chat.completions.create(
        model="gpt-4o",
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}],
    )

    return response.choices[0].message.content.strip()


def build_pdf(resume_text: str, output_path: Path, job_title: str, company: str) -> Path:
    """Render the tailored resume text into a clean PDF."""
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=1.8*cm,
        rightMargin=1.8*cm,
        topMargin=1.5*cm,
        bottomMargin=1.5*cm,
    )

    styles = getSampleStyleSheet()

    name_style = ParagraphStyle("Name",
    fontName="Helvetica-Bold", fontSize=16, leading=20,
    alignment=TA_CENTER, spaceAfter=2,
    textColor=colors.HexColor("#1a1a1a"))

    title_style = ParagraphStyle("Title",
        fontName="Helvetica", fontSize=10, leading=14,
        alignment=TA_CENTER, spaceAfter=2,
        textColor=colors.HexColor("#378ADD"))

    contact_style = ParagraphStyle("Contact",
        fontName="Helvetica", fontSize=9, leading=12,
        alignment=TA_CENTER, spaceAfter=8,
        textColor=colors.HexColor("#555555"))

    section_style = ParagraphStyle("Section",
        fontName="Helvetica-Bold", fontSize=10, leading=14,
        spaceBefore=10, spaceAfter=2,
        textColor=colors.HexColor("#378ADD"))

    body_style = ParagraphStyle("Body",
        fontName="Helvetica", fontSize=9, leading=13,
        spaceAfter=2, textColor=colors.HexColor("#222222"))

    bullet_style = ParagraphStyle("Bullet",
        fontName="Helvetica", fontSize=9, leading=13,
        leftIndent=12, spaceAfter=1,
        textColor=colors.HexColor("#222222"))

    story = []
    lines = resume_text.split("\n")
    current_section = None

    for line in lines:
        line = line.strip()
        if not line:
            story.append(Spacer(1, 3))
            continue

        if line.startswith("NAME:"):
            story.append(Paragraph(line.replace("NAME:", "").strip(), title_style))
        elif line.startswith("TITLE:"):
            story.append(Paragraph(line.replace("TITLE:", "").strip(), contact_style))
        elif line.startswith("CONTACT:"):
            story.append(Paragraph(line.replace("CONTACT:", "").strip(), contact_style))
            story.append(HRFlowable(width="100%", thickness=1,
                                    color=colors.HexColor("#378ADD"), spaceAfter=4))
        elif line.endswith(":") and len(line)<40:
            current_section = line
            story.append(Paragraph(line.rstrip(":"), section_style))
            story.append(HRFlowable(width="100%", thickness=0.3,
                                    color=colors.HexColor("#378ADD"), spaceAfter=3))
        elif line.startswith("•") or line.startswith("-"):
            story.append(Paragraph("• " + line.lstrip("•- "), bullet_style))
        else:
            story.append(Paragraph(line, body_style))

    doc.build(story)
    return output_path


def process_jobs(limit: int = 10) -> list[dict]:
    """
    Fetch unprocessed jobs from DB, tailor resume for each, generate PDF,
    update DB with resume path. Returns list of processed jobs.
    """
    with psycopg2.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, title, company, location, url, description
                FROM jobs
                WHERE applied = FALSE
                  AND resume_path IS NULL
                  AND description IS NOT NULL
                ORDER BY priority DESC, scraped_at DESC
                LIMIT %s
            """, (limit,))
            rows = cur.fetchall()

    results = []
    for job_id, title, company, location, url, description in rows:
        clean_company = company.replace(" ", "").replace(",", "").replace(".", "")[:20]
        clean_title = title.replace(" ", "").replace("/", "").replace("-", "")[:20]
        pdf_path = OUT_DIR / f"GautamSingh_{clean_company}_{clean_title}.pdf"

        log.info(f"Tailoring: {title} @ {company}")
        try:
            tailored = tailor_resume(title, company, description)
            build_pdf(tailored, pdf_path, title, company)

            with psycopg2.connect(DB_URL) as conn:
                with conn.cursor() as cur:
                    cur.execute("UPDATE jobs SET resume_path = %s WHERE id = %s",
                                (str(pdf_path), job_id))
                conn.commit()

            results.append({
                "id": job_id, "title": title, "company": company,
                "location": location, "url": url, "resume_path": str(pdf_path),
            })
            log.info(f"  ✅ PDF saved: {pdf_path.name}")

        except Exception as e:
            log.error(f"  ❌ Failed for {title} @ {company}: {e}")

    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    results = process_jobs(limit=100)
    print(f"\n✅ Tailored {len(results)} resumes.")
    for r in results:
        print(f"  {r['title']} @ {r['company']} → {r['resume_path']}")
