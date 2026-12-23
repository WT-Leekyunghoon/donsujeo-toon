"""halmae_post.py — 스레드 @seoul_halmae 「서울할매」 글 게시 러너.

halmae/queue/YYYY-MM-DD/HHMM.txt (본문 그대로, UTF-8) 를 찾아 한 번에 1편만 게시한다.
- 오늘(KST) 날짜 폴더만 본다. 슬롯 시각 20분 전부터 게시 가능, 5시간 넘게 지난 글은 .skipped 처리.
- 게시되면 파일을 .done 으로 바꾸고 halmae/state.json 에 기록한다.
- 토큰(SEOUL_HALMAE_THREADS_TOKEN)의 계정이 seoul_halmae 가 아니면 절대 게시하지 않는다.
하마툰(run_episode.py)과는 토큰·상태 파일·큐가 모두 분리돼 있다.
"""
import json, os, subprocess, sys, time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "halmae" / "queue"
STATE = ROOT / "halmae" / "state.json"
API = "https://graph.threads.net/v1.0"
RAW = "https://raw.githubusercontent.com/WT-Leekyunghoon/donsujeo-toon/main/"
KST = ZoneInfo("Asia/Seoul")
USERNAME = "seoul_halmae"
REPO = os.environ.get("GITHUB_REPOSITORY", "WT-Leekyunghoon/donsujeo-toon")
TOKEN = os.environ.get("SEOUL_HALMAE_THREADS_TOKEN", "").strip()
MAX_LEN = 500
TOPIC_TAG = "재테크"  # Threads 주제 태그 (본문 밖 topic_tag 파라미터, 2026-12-15 사용자 결정)
EARLY_MIN, STALE_MIN = 20, 300


def log(*a):
    print(*a, flush=True)


def api(method, path, **params):
    params.setdefault("access_token", TOKEN)
    try:
        r = requests.request(method, f"{API}/{path}", params=params, timeout=30)
        data = r.json()
    except Exception as e:  # 네트워크·JSON 오류
        return 0, {"error": {"message": str(e)}}
    if r.status_code >= 400:
        log(f"[api] {method} {path} -> {r.status_code} {data.get('error')}")
    return r.status_code, data


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"account": {}, "posts": [], "last_run": None, "last_error": None}


def save_and_push(state, msg):
    state["posts"] = state["posts"][-60:]
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A", "halmae"], cwd=ROOT, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        return
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=ROOT, check=True)
    for _ in range(4):
        if subprocess.run(["git", "push", "-q"], cwd=ROOT).returncode == 0:
            return
        subprocess.run(["git", "pull", "-q", "--rebase"], cwd=ROOT)
    subprocess.run(["git", "push", "-q"], cwd=ROOT, check=True)


def fail(state, why, code=1):
    log("##[error]" + why)
    state["last_error"] = {"time": datetime.now(KST).isoformat(timespec="seconds"), "error": why}
    save_and_push(state, f"halmae: 실패 기록 — {why[:60]}")
    sys.exit(code)


def pick(now):
    """오늘 큐에서 게시할 파일 하나. (path, slot) 또는 None."""
    d = QUEUE / now.date().isoformat()
    if not d.is_dir():
        return None
    for f in sorted(d.glob("[0-2][0-9][0-5][0-9].txt")):
        slot = f.stem
        t = now.replace(hour=int(slot[:2]), minute=int(slot[2:]), second=0, microsecond=0)
        mins = (now - t).total_seconds() / 60
        if mins > STALE_MIN:
            f.rename(f.with_suffix(".skipped"))
            log(f"[skip] {f.name} — 슬롯 시각에서 {int(mins)}분 지나 게시하지 않음")
            continue
        if mins < -EARLY_MIN:
            log(f"[wait] {f.name} — 아직 시각 전")
            continue
        return f, slot
    return None


def maybe_refresh(state):
    """GH_PAT 가 있을 때만, 30일에 한 번 토큰을 연장해 Secret 에 다시 저장한다."""
    pat = os.environ.get("GH_PAT")
    last = state["account"].get("token_refreshed_at")
    if not pat or (last and datetime.fromisoformat(last) > datetime.now(KST) - timedelta(days=30)):
        return
    if not last:  # 첫 실행: 발급 직후 토큰은 24시간 지나야 연장 가능 — 기준일만 기록
        state["account"]["token_refreshed_at"] = datetime.now(KST).isoformat(timespec="seconds")
        return
    try:
        d = requests.get("https://graph.threads.net/refresh_access_token",
                         params={"grant_type": "th_refresh_token", "access_token": TOKEN},
                         timeout=30).json()
    except Exception as e:
        d = {"error": str(e)}
    if "access_token" not in d:
        log("[token] 연장 실패(게시는 계속):", d.get("error"))
        return
    p = subprocess.run(["gh", "secret", "set", "SEOUL_HALMAE_THREADS_TOKEN", "--repo", REPO],
                       input=d["access_token"], text=True, env={**os.environ, "GH_TOKEN": pat}, cwd=ROOT)
    if p.returncode == 0:
        state["account"]["token_refreshed_at"] = datetime.now(KST).isoformat(timespec="seconds")
        log("[token] 연장·저장 완료")


def main():
    now = datetime.now(KST)
    state = load_state()
    state["last_run"] = now.isoformat(timespec="seconds")
    got = pick(now)
    if not got:
        if TOKEN:  # 게시 없이 토큰 점검만 (계정 확인)
            _, me = api("GET", "me", fields="id,username")
            if "id" not in me:
                fail(state, f"토큰 오류 — Threads 토큰 재발급 필요: {(me.get('error') or {}).get('message')}")
            if me.get("username") != USERNAME:
                fail(state, f"토큰의 계정이 @{me.get('username')} — @{USERNAME} 토큰이 아님")
            state["account"].update(id=me["id"], username=USERNAME,
                                    token_checked_at=now.isoformat(timespec="seconds"))
            state["last_error"] = None
            log(f"[token] OK @{USERNAME}")
        log("[done] 게시할 글 없음")
        save_and_push(state, "halmae: 실행 기록")
        return
    f, slot = got
    date = now.date().isoformat()
    if any(p["date"] == date and p["slot"] == slot for p in state["posts"]):
        f.rename(f.with_suffix(".done"))
        log(f"[done] {date} {slot} 이미 게시됨")
        save_and_push(state, f"halmae: {date} {slot} 중복 정리")
        return
    if not TOKEN:
        fail(state, "SEOUL_HALMAE_THREADS_TOKEN Secret 미설정 — 게시하지 않음", code=0)
    text = f.read_text(encoding="utf-8").strip()
    if not text or len(text) > MAX_LEN:
        fail(state, f"{f.name} 본문 길이 {len(text)}자 — 1~{MAX_LEN}자여야 함")

    code, me = api("GET", "me", fields="id,username")
    if "id" not in me:
        fail(state, f"토큰 오류 — Threads 토큰 재발급 필요: {(me.get('error') or {}).get('message')}")
    if me.get("username") != USERNAME:
        fail(state, f"토큰의 계정이 @{me.get('username')} — @{USERNAME} 토큰이 아니라 게시하지 않음")
    uid = me["id"]
    state["account"].update(id=uid, username=USERNAME)

    video = f.with_suffix(".mp4")
    image = f.with_suffix(".png")
    media = video if video.exists() else image
    if media.exists():  # 같은 이름의 mp4 가 있으면 영상 글, png 가 있으면 이미지 글로 게시
        kind = "video" if media == video else "image"
        url = RAW + media.relative_to(ROOT).as_posix()
        for _ in range(20):  # push 직후 raw URL 반영 대기
            if requests.head(url, timeout=15).status_code == 200:
                break
            time.sleep(6)
        _, c = api("POST", f"{uid}/threads", media_type=kind.upper(), text=text,
                   topic_tag=TOPIC_TAG, **{f"{kind}_url": url})
        tries, wait = 40, 6   # 영상 처리 최대 4분
    else:
        _, c = api("POST", f"{uid}/threads", media_type="TEXT", text=text, topic_tag=TOPIC_TAG)
        tries, wait = 10, 5
    if "id" not in c:
        fail(state, f"컨테이너 생성 실패: {(c.get('error') or {}).get('message')}")
    for _ in range(tries):
        time.sleep(wait)
        _, s = api("GET", c["id"], fields="status,error_message")
        if s.get("status") == "FINISHED":
            break
        if s.get("status") == "ERROR":
            fail(state, f"컨테이너 ERROR: {s.get('error_message')}")
    _, p = api("POST", f"{uid}/threads_publish", creation_id=c["id"])
    if "id" not in p:
        fail(state, f"publish 실패: {(p.get('error') or {}).get('message')}")

    f.rename(f.with_suffix(".done"))
    state["posts"].append({"date": date, "slot": slot, "id": p["id"], "text": text,
                           "video": video.exists(), "image": not video.exists() and image.exists(),
                           "posted_at": datetime.now(KST).isoformat(timespec="seconds")})
    state["last_error"] = None
    maybe_refresh(state)
    log(f"[done] 게시됨 {date} {slot} id={p['id']}")
    save_and_push(state, f"halmae: {date} {slot} 게시")


if __name__ == "__main__":
    main()
