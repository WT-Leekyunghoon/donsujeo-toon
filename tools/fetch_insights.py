"""게시물별 조회수·반응 수집 → state/insights.json (토큰은 출력하지 않음)."""
import json, os, sys, requests
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
API = "https://graph.threads.net/v1.0"
TOKEN = os.environ["THREADS_ACCESS_TOKEN"]
hist = json.loads((ROOT / "state/history.json").read_text())
items = {}
for p in hist.get("posts", []):
    items[p["post_id"]] = {"date": p["date"], "slot": p["slot"], "kind": p.get("kind", "news"), "title": p["title"]}
for e in hist.get("episodes", []):
    if e.get("post_id"):
        items[e["post_id"]] = {"date": e["date"], "slot": e["slot"], "kind": "toon", "title": e["title"]}
out, errs = [], 0
for pid, meta in items.items():
    row = dict(meta, post_id=pid)
    r = requests.get(f"{API}/{pid}", params={"fields": "timestamp,media_type", "access_token": TOKEN}, timeout=20)
    if r.ok:
        row.update(r.json())
    r = requests.get(f"{API}/{pid}/insights",
                     params={"metric": "views,likes,replies,reposts,quotes,shares", "access_token": TOKEN}, timeout=20)
    if r.ok:
        for m in r.json().get("data", []):
            v = m.get("values", [{}])[0].get("value") if m.get("values") else m.get("total_value", {}).get("value")
            row[m["name"]] = v
    else:
        errs += 1
        row["error"] = r.json().get("error", {}).get("message", str(r.status_code))[:120]
    out.append(row)
out.sort(key=lambda x: (x["date"], x["slot"]))
(ROOT / "state/insights.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(f"[insights] {len(out)} posts, errors {errs}")
if out and errs == len(out):
    print("[insights] first error:", out[0].get("error")); sys.exit(1)
