"""Authoritative financial matching engine; all amounts are integer paise."""
from collections import defaultdict
from datetime import date,timedelta
from typing import Any

def groups(rows, field):
    result=defaultdict(list)
    for row in rows:
        result[row[field]].append(row)
    return result

def iso(s):
    if not isinstance(s,str) or len(s)!=10 or date.fromisoformat(s).isoformat()!=s:
        raise ValueError("Dates must use YYYY-MM-DD")
    return s

def clean_id(value):
    if not isinstance(value,str) or not value.strip() or len(value)>300:
        raise ValueError("Invalid or missing ID")
    return value.strip().upper()

def clean_data(data):
    result={}
    for kind in ("orders","shipments","remittances"):
        rows=data.get(kind)
        if not isinstance(rows,list) or len(rows)>100000:
            raise ValueError(f"{kind} must be a list of at most 100,000 rows")
        cleaned=[]
        for r in rows:
            if not isinstance(r,dict): raise ValueError("Invalid row")
            try:
                d={}
                for f in ({"orders":("order_id",),"shipments":("order_id","awb"),"remittances":("remittance_id","awb")}[kind]):
                    d[f]=clean_id(r[f])
                if kind in ("orders","remittances"):
                    c=r["amount_cents"]
                    if type(c) is not int or not 0<=c<=10**12: raise ValueError("Invalid amount")
                    d["amount_cents"]=c
                    d["amount"]=f"{c/100:.2f}"
                if kind=="orders":
                    d["payment_method"]=r["payment_method"]
                    if d["payment_method"] not in ("cod","prepaid","online","card","upi","bank_transfer","paid"): raise ValueError("Invalid payment method")
                if kind=="shipments":
                    d["shipment_status"]=r["shipment_status"]
                    if d["shipment_status"] not in ("delivered","rto","returned","in_transit","pending","cancelled","shipped","undelivered","out_for_delivery"): raise ValueError("Invalid shipment status")
                    d["delivered_date"]=r.get("delivered_date","")
                    if d["shipment_status"]=="delivered" or d["delivered_date"]: iso(d["delivered_date"])
                if kind=="remittances": d["remittance_date"]=iso(r["remittance_date"])
                cleaned.append(d)
            except (KeyError,TypeError,ValueError) as exc:
                raise ValueError(f"{kind} row {len(cleaned)+1}: {exc}") from exc
        result[kind]=cleaned
    return result

def reconcile(data,as_of,grace):
    iso(as_of)
    if type(grace) is not int or not 0<=grace<=90: raise ValueError("Settlement days must be 0–90")
    orders=groups(data["orders"],"order_id")
    shipments=groups(data["shipments"],"order_id")
    awbs=groups(data["shipments"],"awb")
    rem=groups([r for r in data["remittances"] if r["remittance_date"]<=as_of],"remittance_id")
    payments=defaultdict(list)
    blocked=set()
    results=[]; issues=[]
    def issue(status,oid,awb,notes,duplicate_amount=0):
        issues.append(dict(status=status,order_id=oid,awb=awb,expected=None,received=None,difference=None,due="",date="",notes=notes,duplicate_amount=duplicate_amount))
    for rid,rs in rem.items():
        first=rs[0]
        same=all((r["awb"],r["amount_cents"],r["remittance_date"])==(first["awb"],first["amount_cents"],first["remittance_date"]) for r in rs)
        if len(rs)>1:
            issue("Duplicate payment" if same else "Conflicting payment ID","",first["awb"],f"{rid} occurs {len(rs)} times. "+("Counted once." if same else "All conflicting records excluded."),first["amount_cents"]*(len(rs)-1) if same else 0)
        if not same:
            blocked.update(r["awb"] for r in rs)
        else: payments[first["awb"]].append(first)
    for oid,os in orders.items():
        o=os[0]; ss=shipments.get(oid,[]); s=ss[0] if ss else None
        a=s["awb"] if s else ""
        received=sum(p["amount_cents"] for p in payments[a]) if s else 0
        r=dict(order_id=oid,awb=a,expected=None,received=None,difference=None,date=s["delivered_date"] if s else "",due="",status="",notes="")
        if len(os)!=1 or len(ss)>1 or (s and len(awbs[a])>1):
            r.update(status="Mapping conflict",notes="Duplicate order or ambiguous shipment/AWB. Excluded from totals.")
        elif not s: r.update(status="No shipment",notes="Order has no matching shipment; verify mapping.")
        elif a in blocked: r.update(status="Conflicting payment ID",notes="Conflicting remittance references; excluded from totals.")
        elif o["payment_method"]!="cod":
            r.update(status="Prepaid",notes="Outside COD reconciliation scope.")
            if received: issue("Unexpected remittance",oid,a,f"Payment for prepaid order: ₹{received/100:.2f}")
        elif s["shipment_status"]!="delivered" or s["delivered_date"]>as_of:
            r.update(status="Future delivery" if s["delivered_date"]>as_of else "Not delivered",notes="No COD expected as of audit date. "+s["shipment_status"])
            if received: issue("Unexpected remittance",oid,a,f"Payment for non-delivered order: ₹{received/100:.2f}")
        else:
            diff=o["amount_cents"]-received
            due=(date.fromisoformat(s["delivered_date"])+timedelta(days=grace)).isoformat()
            r.update(expected=o["amount_cents"],received=received,difference=diff,due=due)
            if diff==0: r.update(status="Matched",notes="Expected and received amounts match.")
            elif diff<0: r.update(status="Overpaid",notes="Received exceeds expected; investigate excess.")
            elif due>=as_of: r.update(status="Awaiting settlement",notes="Within configured settlement window.")
            elif not received: r.update(status="Missing payment",notes="Overdue with no remittance recorded.")
            else: r.update(status="Short payment",notes="Overdue partial settlement; verify authorized deductions.")
        results.append(r)
    for oid,ss in shipments.items():
        if oid not in orders:
            for s in ss: issue("Unmatched shipment",oid,s["awb"],"Shipment has no corresponding order.")
    for a,ps in payments.items():
        if a not in awbs and ps: issue("Unmatched remittance","",a,f"Payment AWB absent from shipments; received ₹{sum(p['amount_cents'] for p in ps)/100:.2f}")
    eligible=[r for r in results if r["expected"] is not None]
    risk=[r for r in eligible if r["status"] in ("Missing payment","Short payment")]
    return dict(rows=results+issues,expected=sum(r["expected"] for r in eligible),received=sum(r["received"] for r in eligible),risk=sum(r["difference"] for r in risk),pending=sum(r["difference"] for r in eligible if r["status"]=="Awaiting settlement"),matched=sum(r["status"]=="Matched" for r in eligible),eligible=len(eligible),duplicates=sum(r["status"]=="Duplicate payment" for r in issues),excluded=len(results)-len(eligible),riskCount=len(risk))
