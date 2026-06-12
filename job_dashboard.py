"""
Run this from your Job_automation folder:
  python job_dashboard.py
Opens jobs_dashboard.html in your browser.
"""
import os
import webbrowser
from pathlib import Path
from dotenv import load_dotenv
import psycopg2

load_dotenv()
DB_URL = os.getenv("JOB_SEARCH_DB_URL")

def fetch_jobs():
    with psycopg2.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT title, company, location, priority, url, resume_path, applied, scraped_at
                FROM jobs
                ORDER BY priority DESC, scraped_at DESC
            """)
            return cur.fetchall()

def mark_applied(job_url):
    with psycopg2.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE jobs SET applied = TRUE WHERE url = %s", (job_url,))
        conn.commit()

def build_html(jobs):
    rows = ""
    for title, company, location, priority, url, resume_path, applied, scraped_at in jobs:
        stars = "★" * priority + "☆" * (2 - priority)
        priority_color = {"2": "#e24b4a", "1": "#ef9f27", "0": "#888"}.get(str(priority), "#888")
        applied_badge = '<span style="background:#e1f5ee;color:#0f6e56;padding:2px 8px;border-radius:99px;font-size:11px;font-weight:500;">✓ applied</span>' if applied else ''
        resume_badge = '<span style="background:#e6f1fb;color:#0c447c;padding:2px 8px;border-radius:99px;font-size:11px;">📄 resume ready</span>' if resume_path else '<span style="background:#faeeda;color:#854f0b;padding:2px 8px;border-radius:99px;font-size:11px;">⏳ no resume</span>'
        apply_btn = f'<a href="{url}" target="_blank" style="background:#1a1a1a;color:#fff;padding:6px 14px;border-radius:6px;text-decoration:none;font-size:12px;font-weight:500;">Apply →</a>' if not applied else '<span style="color:#aaa;font-size:12px;">Done</span>'
        date_str = scraped_at.strftime("%d %b") if scraped_at else ""

        rows += f"""
        <tr style="border-bottom:1px solid #f0f0f0;">
            <td style="padding:12px 10px;">
                <div style="font-weight:500;font-size:14px;color:#1a1a1a;">{title}</div>
                <div style="font-size:12px;color:#666;margin-top:2px;">{company} · {location or '—'}</div>
            </td>
            <td style="padding:12px 10px;text-align:center;">
                <span style="color:{priority_color};font-size:16px;">{stars}</span>
            </td>
            <td style="padding:12px 10px;">
                <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
                    {resume_badge}
                    {applied_badge}
                </div>
            </td>
            <td style="padding:12px 10px;color:#aaa;font-size:12px;">{date_str}</td>
            <td style="padding:12px 10px;text-align:right;">{apply_btn}</td>
        </tr>"""

    total = len(jobs)
    applied_count = sum(1 for j in jobs if j[6])
    priority2 = sum(1 for j in jobs if j[3] == 2)
    priority1 = sum(1 for j in jobs if j[3] == 1)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>Job Dashboard — Eden</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, sans-serif; background: #f8f9fa; color: #1a1a1a; padding: 24px; }}
  .container {{ max-width: 1000px; margin: 0 auto; }}
  h1 {{ font-size: 20px; font-weight: 500; margin-bottom: 4px; }}
  .subtitle {{ font-size: 13px; color: #888; margin-bottom: 20px; }}
  .stats {{ display: flex; gap: 12px; margin-bottom: 20px; }}
  .stat {{ background: #fff; border: 1px solid #eee; border-radius: 10px; padding: 14px 20px; flex: 1; }}
  .stat-num {{ font-size: 26px; font-weight: 500; }}
  .stat-label {{ font-size: 12px; color: #888; margin-top: 2px; }}
  table {{ width: 100%; background: #fff; border-radius: 12px; border: 1px solid #eee; border-collapse: collapse; overflow: hidden; }}
  th {{ padding: 10px 10px; text-align: left; font-size: 11px; font-weight: 500; color: #888; text-transform: uppercase; letter-spacing: 0.05em; border-bottom: 1px solid #f0f0f0; background: #fafafa; }}
  tr:hover {{ background: #fafafa; }}
  .refresh-btn {{ background: #1a1a1a; color: #fff; border: none; padding: 8px 16px; border-radius: 6px; font-size: 13px; cursor: pointer; margin-bottom: 16px; }}
</style>
</head>
<body>
<div class="container">
  <h1>Job Search Dashboard</h1>
  <p class="subtitle">Eden · Refresh every morning after running scraper + tailor</p>

  <div class="stats">
    <div class="stat">
      <div class="stat-num">{total}</div>
      <div class="stat-label">Total jobs</div>
    </div>
    <div class="stat">
      <div class="stat-num" style="color:#e24b4a;">{priority2}</div>
      <div class="stat-label">★★ Priority</div>
    </div>
    <div class="stat">
      <div class="stat-num" style="color:#ef9f27;">{priority1}</div>
      <div class="stat-label">★☆ Good fit</div>
    </div>
    <div class="stat">
      <div class="stat-num" style="color:#1d9e75;">{applied_count}</div>
      <div class="stat-label">Applied</div>
    </div>
  </div>

  <table>
    <thead>
      <tr>
        <th>Role</th>
        <th style="text-align:center;">Fit</th>
        <th>Status</th>
        <th>Added</th>
        <th style="text-align:right;">Action</th>
      </tr>
    </thead>
    <tbody>
      {rows}
    </tbody>
  </table>

  <p style="margin-top:16px;font-size:12px;color:#aaa;">
    To mark a job as applied, run: <code>psql -U eden -d job_search -h localhost -c "UPDATE jobs SET applied = TRUE WHERE title = 'Job Title';"</code>
  </p>
</div>
</body>
</html>"""

if __name__ == "__main__":
    jobs = fetch_jobs()
    html = build_html(jobs)
    out = Path("jobs_dashboard.html")
    out.write_text(html, encoding="utf-8")
    print(f"✅ Dashboard saved: {out.resolve()}")
    webbrowser.open(str(out.resolve()))