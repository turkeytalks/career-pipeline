import json
import re
import requests
import html
from datetime import datetime, timezone

with open("sources.json") as f:
    sources = json.load(f)

jobs = []
successful = 0

def clean(text):
    return re.sub(
        r"\s+", " ",
        re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    ).strip()

def extract(text, pattern):
    matches = re.findall(pattern, text, re.I)
    return " | ".join(dict.fromkeys(matches))[:700] if matches else "Not specified"

for source in sources:
    company = source["company"]
    board = source["board"]

    try:
        response = requests.get(
            f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
            params={"content": "true"},
            timeout=30
        )
        response.raise_for_status()
        listings = response.json()["jobs"]
        successful += 1

        for job in listings:
            title = job.get("title", "")
            body = clean(job.get("content", ""))
            url = job.get("absolute_url", "")

            if not url.startswith("https://"):
                continue

            if not re.search(
                r"intern|fellow|analyst|associate|policy|research|strategy|acquisition|government affairs",
                title, re.I
            ):
                continue

            if re.search(
                r"\bsenior\b|\bprincipal\b|\bdirector\b|\bmanager\b|\bstaff\b",
                title, re.I
            ):
                continue

            keywords = [
                "national security", "defense",
                "policy", "acquisition", "cyber",
                "nuclear", "intelligence", "space",
                "biotechnology", "artificial intelligence",
                "fusion", "government affairs"
            ]

            matched = [
                k for k in keywords
                if k in (title + " " + body).lower()
            ]

            if not matched:
                continue

            jobs.append({
                "title": title,
                "company": company,
                "location": job.get("location", {}).get(
                    "name", "Not specified"
                ),
                "salary": extract(
                    body,
                    r"[^.!?;]{0,50}\$\d[\d,.]*[^.!?;]{0,65}"
                ),
                "clearance": extract(
                    body,
                    r"[^.!?;]{0,90}(?:clearance|TS/SCI|Top Secret)[^.!?;]{0,100}"
                ),
                "degree": extract(
                    body,
                    r"[^.!?;]{0,90}(?:bachelor|master|PhD|degree|currently enrolled)[^.!?;]{0,100}"
                ),
                "requirements": extract(
                    body,
                    r"[^.!?;]{0,90}(?:years of experience|citizenship|U\.S\. citizen|ITAR|work authorization)[^.!?;]{0,100}"
                ),
                "deadline": "Not specified",
                "updated": job.get("updated_at", ""),
                "focus": ", ".join(matched),
                "url": url,
                "fit": "Keyword alignment: " + ", ".join(matched)
            })

        print(f"Success: {company}")

    except Exception as error:
        print(f"Failed: {company}: {error}")

if successful == 0:
    raise RuntimeError("No job feeds responded.")

unique = {job["url"]: job for job in jobs}

with open("jobs.json", "w") as f:
    json.dump(list(unique.values()), f, indent=2)

print(f"Found {len(unique)} matching opportunities.")
