"""
job_search_automation/dags/job_search_dag.py
Airflow DAG — runs every morning at 7am IST:
  scrape → tailor → digest
"""
from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator

# ── default args ──────────────────────────────────────────────────────────────
default_args = {
    "owner": "eden",
    "depends_on_past": False,
    "email_on_failure": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

# ── dag definition ────────────────────────────────────────────────────────────
with DAG(
    dag_id="job_search_pipeline",
    default_args=default_args,
    description="Daily job scrape → resume tailor → digest email",
    schedule_interval="30 1 * * *",  # 7:00 AM IST = 01:30 UTC
    start_date=datetime(2026, 6, 1),
    catchup=False,
    tags=["job_search", "automation"],
) as dag:

    # ── task 1: scrape ────────────────────────────────────────────────────────
    def scrape_task(**context):
        import sys
        sys.path.insert(0, "/opt/airflow/dags/../scripts")
        from scraper import run_scraper
        new_jobs = run_scraper()
        context["ti"].xcom_push(key="new_job_count", value=len(new_jobs))
        print(f"Scraped {len(new_jobs)} new jobs.")
        return len(new_jobs)

    t_scrape = PythonOperator(
        task_id="scrape_jobs",
        python_callable=scrape_task,
        provide_context=True,
    )

    # ── task 2: tailor resumes ────────────────────────────────────────────────
    def tailor_task(**context):
        import sys
        sys.path.insert(0, "/opt/airflow/dags/../scripts")
        from resume_tailor import process_jobs
        new_count = context["ti"].xcom_pull(key="new_job_count", task_ids="scrape_jobs") or 0
        if new_count == 0:
            print("No new jobs — skipping tailor step.")
            return 0
        results = process_jobs(limit=15)
        print(f"Tailored {len(results)} resumes.")
        return len(results)

    t_tailor = PythonOperator(
        task_id="tailor_resumes",
        python_callable=tailor_task,
        provide_context=True,
    )

    # ── task 3: send digest ───────────────────────────────────────────────────
    def digest_task(**context):
        import sys
        sys.path.insert(0, "/opt/airflow/dags/../scripts")
        from digest import run_digest
        n = run_digest()
        print(f"Digest sent for {n} jobs.")
        return n

    t_digest = PythonOperator(
        task_id="send_digest",
        python_callable=digest_task,
        provide_context=True,
    )

    # ── pipeline order ────────────────────────────────────────────────────────
    t_scrape >> t_tailor
