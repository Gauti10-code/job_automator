"""
job_search_automation/scripts/scraper.py
Scrapes LinkedIn/Indeed for DE/DA roles and stores new ones in PostgreSQL.
"""
import os
import hashlib#generates a unique id for each job by hashing company+ title+location(so no duplicates)
import logging
from datetime import datetime, timedelta
from dotenv import load_dotenv
load_dotenv()

import pandas as pd
import psycopg2#python's postgresql connector
from psycopg2.extras import execute_values
from jobspy import scrape_jobs  # library that actually scrapes LinkedIn and Indeed

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger(__name__)

# ── config ────────────────────────────────────────────────────────────────────
DB_URL = os.getenv("JOB_SEARCH_DB_URL", "postgresql://eden:password@localhost:5432/job_search")

SEARCH_TERMS = [
    "Data Engineer",
    "Analytics Engineer",
    "Data Analyst",
    "Python Developer Data",
]

LOCATIONS = ["India", "Remote"]

TARGET_COMPANIES = {
    "blinkit", "swiggy", "zepto", "country delight", "razorpay",
    "phonepe", "cred", "groww", "meesho", "zomato", "dunzo",
    "juspay", "slice", "urban company", "mpl", "dream11",
}

EXCLUDE_KEYWORDS = ["senior", "lead", "principal", "head of", "director", "10+ years", "8+ years", "7+ years", "6+ years", "5+ years", "4+ years", "staff", "manager", "architect"]

MIN_YOE_FILTER = True   # filter out jobs clearly needing 5+ years
# ──────────────────────────────────────────────────────────────────────────────


def get_connection():
    return psycopg2.connect(DB_URL)


def init_db():
    """Create tables if they don't exist."""
    ddl = """
    CREATE TABLE IF NOT EXISTS jobs (
        id           TEXT PRIMARY KEY,
        title        TEXT,
        company      TEXT,
        location     TEXT,
        source       TEXT,
        url          TEXT,
        description  TEXT,
        date_posted  DATE,
        scraped_at   TIMESTAMP DEFAULT NOW(),
        priority     INT DEFAULT 0,
        applied      BOOLEAN DEFAULT FALSE,
        resume_path  TEXT,
        notes        TEXT
    );

    CREATE TABLE IF NOT EXISTS outreach (
        id          SERIAL PRIMARY KEY,
        name        TEXT,
        role        TEXT,
        company     TEXT,
        linkedin_url TEXT,
        message_sent TEXT,
        sent_at     TIMESTAMP,
        replied_at  TIMESTAMP,
        status      TEXT DEFAULT 'pending'
    );
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(ddl)
        conn.commit()
    log.info("DB tables verified.")


def job_id(row: dict) -> str:
    key = f"{row.get('company', '')}::{row.get('title', '')}::{row.get('location', '')}"
    return hashlib.md5(key.encode()).hexdigest()


def is_relevant(row: pd.Series) -> bool:
    """Filter for seniority and relevance."""
    title = str(row.get("title", "")).lower()
    desc  = str(row.get("description", "")).lower()
    company = str(row.get("company", "")).lower()

    # exclude senior roles unless the company is a top target
    for kw in EXCLUDE_KEYWORDS:
        if kw in title:
            return False

    # boost target companies
    for tc in TARGET_COMPANIES:
        if tc in company:
            return True

    # keep if title contains a relevant term
    for term in ["data engineer", "analytics engineer", "data analyst", "etl", "pipeline"]:
        if term in title:
        # also check description for experience requirements
            for exp_kw in ["5+ years", "6+ years", "7+ years", "8+ years", "10+ years", "5 years experience", "minimum 5","4+ years", "4 years experience",
               "minimum 4"]:
                if exp_kw in desc:
                    return False
            return True
    return False


def assign_priority(row: pd.Series) -> int:
    """0 = standard, 1 = good fit, 2 = top priority."""
    company = str(row.get("company", "")).lower()
    desc    = str(row.get("description", "")).lower()
    score   = 0

    for tc in TARGET_COMPANIES:
        if tc in company:
            score += 2
            break

    for kw in ["airflow", "kafka", "dbt", "spark", "fmcg", "postgresql", "fastapi", "python"]:
        if kw in desc:
            score += 1

    return min(score, 2)


def scrape_new_jobs() -> list[dict]:
    """Scrape all search terms and return deduped list of relevant new jobs."""
    all_jobs: list[dict] = []

    for term in SEARCH_TERMS:
        for location in LOCATIONS:
            log.info(f"Scraping: '{term}' in {location}")
            try:
                df = scrape_jobs(
                    site_name=["linkedin", "indeed"],
                    search_term=term,
                    location=location,
                    results_wanted=30,
                    hours_old=24,
                    country_indeed="India",
                )
                if df is not None and not df.empty:
                    log.info(f"  → {len(df)} results")
                    all_jobs.extend(df.to_dict("records"))
            except Exception as e:
                log.warning(f"Scrape failed for '{term}' / {location}: {e}")

    # dedupe by generated ID
    seen = set()
    unique = []
    for row in all_jobs:
        jid = job_id(row)
        if jid not in seen:
            seen.add(jid)
            row["_id"] = jid
            unique.append(row)

    # filter relevance
    df_all = pd.DataFrame(unique)
    if df_all.empty:
        log.info("No jobs scraped.")
        return []

    df_filtered = df_all[df_all.apply(is_relevant, axis=1)].copy()
    df_filtered["priority"] = df_filtered.apply(assign_priority, axis=1)

    log.info(f"Filtered {len(df_filtered)} relevant jobs from {len(df_all)} total.")
    return df_filtered.to_dict("records")


def insert_new_jobs(jobs: list[dict]) -> list[dict]:
    """Insert only jobs not already in DB. Returns newly inserted jobs."""
    if not jobs:
        return []

    with get_connection() as conn:
        with conn.cursor() as cur:
            # fetch existing IDs
            cur.execute("SELECT id FROM jobs")
            existing = {r[0] for r in cur.fetchall()}

            new_jobs = [j for j in jobs if j["_id"] not in existing]
            if not new_jobs:
                log.info("No new jobs to insert.")
                return []

            rows = [
                (
                    j["_id"],
                    j.get("title"),
                    j.get("company"),
                    j.get("location"),
                    j.get("site"),
                    j.get("job_url"),
                    str(j.get("description") or "")[:5000],
                    j.get("date_posted") if j.get("date_posted") and str(j.get("date_posted")) != "nan" else None,
                    j.get("priority", 0),
                )
                for j in new_jobs
            ]
            execute_values(cur, """
                INSERT INTO jobs (id, title, company, location, source, url, description, date_posted, priority)
                VALUES %s ON CONFLICT (id) DO NOTHING
            """, rows)
        conn.commit()

    log.info(f"Inserted {len(new_jobs)} new jobs.")
    return new_jobs


def run_scraper() -> list[dict]:
    """Entry point for Airflow task."""
    init_db()
    jobs = scrape_new_jobs()
    new_jobs = insert_new_jobs(jobs)
    return new_jobs


if __name__ == "__main__":
    new = run_scraper()
    print(f"\n✅ {len(new)} new jobs found today.")
    for j in sorted(new, key=lambda x: -x.get("priority", 0))[:10]:
        print(f"  [{j.get('priority',0)}★] {j.get('title')} @ {j.get('company')} — {j.get('location')}")
