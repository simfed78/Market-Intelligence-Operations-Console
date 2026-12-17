"""Private SPX archive -> descriptive summary; no network, orders or raw export."""
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo
import argparse
import json
import math

NY = ZoneInfo("America/New_York")
SCHEMA = "spx-archive-insights.v1"
METRICS = ("median_session_range", "median_opening_range_30m", "median_bar_body",
           "median_upper_wick", "median_lower_wick", "or_both_sides", "or_up_only",
           "or_down_only", "or_neither")
def stamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Timezone required")
    return dt.astimezone(timezone.utc)

def build(records, calendar):
    """Calendar must be independently verified; session close times are NY local."""
    groups = defaultdict(dict)
    for r in records:
        if r.get("instrument") != "^GSPC" or r.get("series") not in {"OHLC_1m","OHLC_5m","OHLC_15m"}:
            continue
        p = r["payload"]
        start, end = stamp(p["bar_start"]), stamp(r["observed_at"])
        acquired = stamp(r["acquired_at"])
        available = stamp(r["available_at"]) if r.get("available_at") else None
        step = int(r["series"][5:-1])
        if end-start != timedelta(minutes=step) or end>acquired or (available and not end<=available<=acquired):
            raise ValueError("Invalid bar chronology")
        if r["quality"] not in {"VALID","UNVERIFIED","DEGRADED"}:
            continue
        if r["quality"]=="VALID" and available is None:
            raise ValueError("VALID without availability")
        day = start.astimezone(NY).date().isoformat()
        if day not in calendar:
            continue
        o,h,l,c = tuple(float(p[k]) for k in ("open","high","low","close"))
        if not all(math.isfinite(x) and x>0 for x in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:
            raise ValueError("Invalid OHLC")
        group = groups[(day,r["source"],step)]
        value=(o,h,l,c,r["quality"],available is not None,acquired)
        old=group.get(start)
        if old is not None and old[-1]==acquired and old!=value:
            raise ValueError("Conflicting simultaneous revisions")
        if old is None or acquired>old[-1]:
            group[start]=value
    cohorts=defaultdict(list)
    for (day,source,step), bars in groups.items():
        opening=datetime.combine(datetime.fromisoformat(day).date(),time(9,30),NY).astimezone(timezone.utc)
        closing=datetime.combine(datetime.fromisoformat(day).date(),time.fromisoformat(calendar[day]),NY).astimezone(timezone.utc)
        count=int((closing-opening).total_seconds()//(60*step))
        expected={opening+timedelta(minutes=i*step) for i in range(count)}
        if not count or set(bars)!=expected:
            continue
        seq=[bars[t] for t in sorted(expected)]
        n=30//step
        or_high=max(x[1] for x in seq[:n]);or_low=min(x[2] for x in seq[:n])
        up=any(x[1]>or_high for x in seq[n:]); down=any(x[2]<or_low for x in seq[n:])
        cohorts[(source,step)].append((day,seq,or_high-or_low,up,down))
    summaries=[]
    for (source,step), items in sorted(cohorts.items(),key=lambda x:(-len(x[1]),{5:0,1:1,15:2}[x[0][1]],x[0][0])):
        bars=[x for _,seq,*_ in items for x in seq]
        numbers={
          "median_session_range":median(max(x[1] for x in seq)-min(x[2] for x in seq) for _,seq,*_ in items),
          "median_opening_range_30m":median(i[2] for i in items),
          "median_bar_body":median(abs(x[3]-x[0]) for x in bars),
          "median_upper_wick":median(x[1]-max(x[0],x[3]) for x in bars),
          "median_lower_wick":median(min(x[0],x[3])-x[2] for x in bars),
          "or_both_sides":sum(i[3] and i[4] for i in items),
          "or_up_only":sum(i[3] and not i[4] for i in items),
          "or_down_only":sum(i[4] and not i[3] for i in items),
          "or_neither":sum(not i[3] and not i[4] for i in items)}
        summaries.append({"source":source,"interval_minutes":step,"complete_sessions":len(items),
          "bars":len(bars),"first_session":min(i[0] for i in items),"last_session":max(i[0] for i in items),
          "pit_bars":sum(x[4]=="VALID" and x[5] for x in bars),
          "metrics":{k:round(v,4) for k,v in numbers.items()}})
    return {"schema":SCHEMA,"instrument":"^GSPC","generated_at":datetime.now(timezone.utc).isoformat(),
      "calendar_sessions":len(calendar),"cohorts":summaries}

def validate(doc):
    if not isinstance(doc,dict) or set(doc)!={"schema","instrument","generated_at","calendar_sessions","cohorts"} or doc["schema"]!=SCHEMA or doc["instrument"]!="^GSPC":
        raise ValueError("Not a private SPX aggregate")
    stamp(doc["generated_at"])
    def integer(x): return type(x) is int and x>=0
    if not integer(doc["calendar_sessions"]) or not isinstance(doc["cohorts"],list) or len(doc["cohorts"])>30:
        raise ValueError("Invalid coverage")
    for c in doc["cohorts"]:
        if set(c)!={"source","interval_minutes","complete_sessions","bars","first_session","last_session","pit_bars","metrics"}:
            raise ValueError("Unexpected cohort fields")
        if not isinstance(c["source"],str) or not 1<=len(c["source"])<=200 or c["interval_minutes"] not in (1,5,15):
            raise ValueError("Invalid source or frequency")
        if not all(integer(c[k]) for k in ("complete_sessions","bars","pit_bars")) or not 0<c["complete_sessions"]<=doc["calendar_sessions"] or not 0<=c["pit_bars"]<=c["bars"]:
            raise ValueError("Invalid cohort counts")
        if datetime.fromisoformat(c["first_session"])>datetime.fromisoformat(c["last_session"]):
            raise ValueError("Invalid dates")
        m=c["metrics"]
        if set(m)!=set(METRICS) or not all(type(v) in (float,int) and math.isfinite(v) and v>=0 for v in m.values()):
            raise ValueError("Invalid metrics")
        if not all(integer(m[k]) for k in METRICS[5:]) or sum(m[k] for k in METRICS[5:])!=c["complete_sessions"]:
            raise ValueError("Invalid opening range counts")
    return doc

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--warehouse",nargs="+",type=Path,required=True)
    parser.add_argument("--calendar",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    a=parser.parse_args()
    records=[]
    for path in a.warehouse:
        records.extend(json.loads(path.read_text()))
    doc=validate(build(records,json.loads(a.calendar.read_text())))
    if not doc["cohorts"]:
        raise ValueError("No complete sessions")
    with a.out.open("x") as f:
        json.dump(doc,f,indent=2,allow_nan=False)
if __name__=="__main__":
    main()
