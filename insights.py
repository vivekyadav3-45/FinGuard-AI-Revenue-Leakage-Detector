"""Local ML ranking plus grounded, deterministic financial Q&A."""
from collections import defaultdict
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression
from datetime import date
import re

def analyze(audit,as_of):
    rows=[r for r in audit["rows"] if r["expected"] is not None and r["due"]<as_of]
    ranked=[]
    if len(rows)>=10:
        features=[[r["expected"]/100, r["received"]/100, r["difference"]/max(1,r["expected"]), (date.fromisoformat(as_of)-date.fromisoformat(r["due"])).days] for r in rows]
        model=IsolationForest(n_estimators=100, contamination=0.1,random_state=42,n_jobs=1)
        labels=model.fit_predict(features)
        scores=-model.score_samples(features)
        for r,label,score in zip(rows,labels,scores):
            if label==-1:
                ranked.append(dict(order_id=r["order_id"],awb=r["awb"],status=r["status"],difference=r["difference"],score=round(float(score),4),reason="Unusual combination of order value, settlement amount, relative difference and overdue age. Review supporting records."))
        ranked.sort(key=lambda r:r["score"],reverse=True)
    monthly=defaultdict(int)
    for r in audit["rows"]:
        if r["expected"] is not None and r["date"]: monthly[r["date"][:7]]+=r["received"]
    # This is a delivery-cohort settlement projection, not bank cash-flow.
    complete=[(m,v) for m,v in sorted(monthly.items()) if m<as_of[:7]]
    forecast=None
    if len(complete)>=4:
        x=[[int(m[:4])*12+int(m[5:])] for m,v in complete]
        y=[v for _,v in complete]
        next_x=int(as_of[:4])*12+int(as_of[5:7])
        reg=LinearRegression().fit(x,y)
        forecast=dict(month=as_of[:7],amount=max(0,round(float(reg.predict([[next_x]])[0]))),months=len(complete),historical=[dict(month=m,amount=v) for m,v in complete],description="Illustrative linear projection of receipts by delivery cohort using completed months. Not bank cash flow; seasonal changes and incomplete settlements may distort the estimate.")
    return dict(model="Isolation Forest",sample_size=len(rows),anomalies=ranked,forecast=forecast,warning="ML scores are relative anomaly rankings, not fraud probabilities or confirmed losses. At least 10 overdue eligible deliveries are needed.")

def money(c): return f"₹{c/100:,.2f}"
def answer(question,audit,as_of,analysis):
    q=question.lower().strip()
    rows=audit["rows"]
    orders=[r for r in rows if r["expected"] is not None]
    risks=sorted([r for r in orders if r["status"] in ("Missing payment","Short payment")],key=lambda r:r["difference"],reverse=True)
    for r in orders:
        if any(k and k.lower() in q for k in (r["order_id"],r["awb"])):
            return f"{r['order_id']} / {r['awb']}: {r['status']}. Expected {money(r['expected'])}, received {money(r['received'])}, difference {money(r['difference'])}; due {r['due']}. {r['notes']}"
    if re.search(r"forecast|predict|projection",q):
        f=analysis["forecast"]
        return f"Delivery-cohort receipt projection for {f['month']}: {money(f['amount'])}. {f['description']}" if f else "Not enough completed monthly cohorts to generate a projection (minimum four)."
    if re.search(r"anomal|fraud|machine learning|model",q):
        return f"Isolation Forest flagged {len(analysis['anomalies'])} of {analysis['sample_size']} eligible overdue records. {analysis['warning']} Review the AI Insights table."
    if re.search(r"duplicate|repeat",q): return f"{audit['duplicates']} repeated payment IDs detected and counted once. Conflicting IDs are excluded from totals and flagged separately."
    if re.search(r"missing|short|top|recover|leak|risk|action|investigat|priority",q):
        top="; ".join(f"{r['order_id']} ({r['status']}, {money(r['difference'])})" for r in risks[:5])
        return f"As of {as_of}, {len(risks)} overdue orders have potential discrepancies totaling {money(audit['risk'])}. "+(f"Highest priority: {top}. Verify settlement terms and legitimate deductions before disputing." if top else "No overdue missing or short payments in the current audit.")
    if re.search(r"pending|await|due|settlement window",q): return f"{money(audit['pending'])} remains within the settlement window and is not treated as overdue leakage."
    if re.search(r"summary|overview|total|received|expected|match|report|revenue|collection",q):
        rate=audit['matched']/max(1,audit['eligible'])*100
        return f"Audit date {as_of}: {audit['eligible']} eligible deliveries, {money(audit['expected'])} expected, {money(audit['received'])} received, {money(audit['risk'])} potential overdue discrepancies, and {rate:.1f}% of eligible orders exactly matched. {audit['excluded']} orders were excluded from COD totals."
    return "I can explain your current audit: ask for a summary, missing or short payments, top discrepancies, duplicate IDs, pending settlements, anomalies, a receipt projection, or a specific order/AWB. This assistant does not use a language model or invent answers."
