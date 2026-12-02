"""D12 (27 Nov 2026): acts dated more than 31 days AFTER the issue that prints them (impossible as printed). Read-only: reads each act's
heading in the page TEXT LAYER (gazette.sqlite; for scanned issues that layer is itself OCR, so agreement is not proof: only the page
image decides) and says whether that layer shows the stored date, a different date, or
could not be parsed; counts the change events that target these acts (the status engine ignores a change whose cited date is > 3 days
from the act's date). Changes no data: the act page shows a note instead (web/app.js lateDate). Output: JSON list (argument 1).
Usage: python3 -I late_act_dates.py <out.json>"""
import sqlite3, re, json, unicodedata
D="/home/simon/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte/"
L=sqlite3.connect(f"file:{D}legal_graph.sqlite?mode=ro", uri=True); G=sqlite3.connect(f"file:{D}gazette.sqlite?mode=ro", uri=True)
MFR={m:i+1 for i,m in enumerate("janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split())}
MAR={"يناير":1,"فبراير":2,"مارس":3,"ابريل":4,"أبريل":4,"إبريل":4,"مايو":5,"يونيو":6,"يوليو":7,"اغسطس":8,"أغسطس":8,"غشت":8,"سبتمبر":9,"اكتوبر":10,"أكتوبر":10,"نوفمبر":11,"نفمبر":11,"ديسمبر":12,"دجمبر":12}
fold=lambda s:"".join(c for c in unicodedata.normalize("NFD",s.lower()) if unicodedata.category(c)!="Mn")
rows=L.execute("""select w.act_id,w.edition,w.type_class,w.number,w.number_year,w.date,i.pub_date,w.file,w.page,w.twin_act_id
  from work w join issue i on i.file=w.file where julianday(w.date)-julianday(i.pub_date) > 31 order by w.file,w.page""").fetchall()
out=[]
for aid,ed,tc,num,ny,date,pub,f,pg,twin in rows:
    n=str(num).lstrip("0") or "0"
    txt=""
    for p in (pg,pg+1,pg-1):
        r=G.execute("select text from page where file=? and page=?",(f,p)).fetchone()
        if r and r[0]: txt+= "\n"+r[0]
    printed=None; ctx=""
    if ed=="fr":
        y4=str(ny); y2=y4[-2:]
        num_rx=r"n\s*[°o]\s*(?:(?:"+y4+"|"+y2+r")\s*[-./]\s*0*"+n+"|0*"+n+r"(?:\s*[-./]\s*(?:"+y4+"|"+y2+r"))?)(?![\d])(?!\s*[-./]\s*\d)"
        for m in re.finditer(num_rx+r"[^\n]{0,30}?\bdu\s+(\d{1,2})\s*(?:er)?\s+([A-Za-zÀ-ÿ]+)\s+(\d{4})", txt, re.I):
            mo=MFR.get(fold(m.group(2))); 
            if mo: printed=f"{m.group(3)}-{mo:02d}-{int(m.group(1)):02d}"; ctx=m.group(0)[:120]; break
    else:
        for m in re.finditer(r"0*"+n+r"\b[^\n]{0,40}?(?:بتاريخ|الصادر في|في)\s+(\d{1,2})\s+(\S+)\s+(\d{4})", txt):
            mo=MAR.get(m.group(2).strip("،,")); 
            if mo: printed=f"{m.group(3)}-{mo:02d}-{int(m.group(1)):02d}"; ctx=m.group(0)[:120]; break
    ev=L.execute("select count(*), sum(case when target_date is not null and abs(julianday(target_date)-julianday(?))>3 then 1 else 0 end) from event "
                 "where target_class=? and cast(target_number as int)=? and cast(target_year as int)=? and kind not like '%unverified'",(date,tc,int(num),int(ny))).fetchone()
    cls = "printed_as_stored" if printed==date else ("printed_differs" if printed else "heading_not_found")
    out.append(dict(act_id=aid,date=date,issue_date=pub,num_year=ny,printed=printed,cls=cls,ctx=ctx,file=f,page=pg,events=ev[0],events_far=ev[1] or 0,twin=twin))
import collections
print(collections.Counter(o["cls"] for o in out))
print("events targeting these acts:", sum(o["events"] for o in out), "of which cited date >3 days from the stored date:", sum(o["events_far"] for o in out))
for o in out:
    if o["cls"]!="printed_as_stored": print(o["cls"], o["act_id"], o["date"], o["issue_date"], "| printed:", o["printed"], "|", o["ctx"][:90].replace("\n"," "))
import sys; json.dump(out,open(sys.argv[1] if len(sys.argv)>1 else "late-act-dates.json","w"),ensure_ascii=False,indent=1)
