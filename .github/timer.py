"""準時觸發器:GitHub 的排程常晚 4~8 小時,所以每 2 小時叫醒一次,離目標時間 3.5 小時以內就等到點,再啟動更新;錯過 4 小時內就立刻補跑。
用法:python timer.py <workflow 檔名> "15:05@1-5" "05:10@2-6"  (台北時間@星期,1 = 週一)"""
import json, os, subprocess, sys, time
from datetime import datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8)); WAIT, LATE, LIFE = 3.5 * 3600, 4 * 3600, 5.5 * 3600


def targets(now, specs):
    o = []
    for s in specs:
        hm, wd = s.split("@"); h, m = map(int, hm.split(":")); a, b = map(int, wd.split("-"))
        for k in range(-1, 5):
            t = (now + timedelta(days=k)).replace(hour=h, minute=m, second=0, microsecond=0)
            if a <= t.isoweekday() <= b: o.append(t)
    return sorted(o)


def runs(wf):
    r = subprocess.run(["gh", "run", "list", "-w", wf, "-L", "15", "--json", "createdAt,conclusion"], capture_output=True, text=True, check=True).stdout
    return [datetime.fromisoformat(x["createdAt"].replace("Z", "+00:00")) for x in json.loads(r) if x["conclusion"] not in ("failure", "cancelled")]


def main(wf, specs, now=lambda: datetime.now(TPE), sleep=time.sleep, runs=runs, fire=None):
    fire = fire or (lambda w: subprocess.run(["gh", "workflow", "run", w, "--ref", os.environ.get("GITHUB_REF_NAME", "main")], check=True)); t0 = now(); done = set()
    while True:
        n = now(); T = [t for t in targets(n, specs) if t not in done]
        past = [t for t in T if 0 <= (n - t).total_seconds() <= LATE]
        if past:
            t = past[-1]; done |= set(past)
            if any(r >= t - timedelta(minutes=2) for r in runs(wf)): print(f"{t:%m/%d %H:%M} 已經跑過"); continue
            print(f"{n:%m/%d %H:%M} 啟動更新(目標 {t:%m/%d %H:%M})", flush=True); fire(wf); continue
        nx = next((t for t in T if t > n), None); w = (nx - n).total_seconds() if nx else 9e9
        if w > WAIT or (nx - t0).total_seconds() > LIFE: print(f"{n:%m/%d %H:%M} 下一次 {nx:%m/%d %H:%M} 還早,交給之後的排程"); return
        print(f"{n:%m/%d %H:%M} 等到 {nx:%m/%d %H:%M}", flush=True); sleep(w + 1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
