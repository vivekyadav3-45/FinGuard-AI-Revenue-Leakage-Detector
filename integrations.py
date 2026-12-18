"""Read-only, explicitly triggered provider API calls. No credentials persisted."""
import json,re,urllib.request,urllib.error,urllib.parse
from decimal import Decimal,InvalidOperation
from datetime import date,datetime,timedelta,timezone
from reconciliation import clean_data
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
def request_json(url,headers,body=None):
    opener=urllib.request.build_opener(NoRedirect())
    req=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers={**headers,"Accept":"application/json",**({"Content-Type":"application/json"} if body is not None else {})},method="POST" if body is not None else "GET")
    try:
        with opener.open(req,timeout=20) as resp:
            raw=resp.read(12*1024*1024+1)
        if len(raw)>12*1024*1024:raise ValueError("Provider response exceeds 12 MB. Use a smaller date range.")
        return json.loads(raw)
    except urllib.error.HTTPError as e:
        raise ValueError(f"Provider HTTP {e.code}. Check access token, scopes and quota.") from None
    except (urllib.error.URLError,TimeoutError,OSError,json.JSONDecodeError):
        raise ValueError("Provider connection failed or returned invalid JSON. Check internet access and provider availability.") from None
def day(value):
    if not value:return ""
    s=str(value)[:10]
    try:return date.fromisoformat(s).isoformat()
    except ValueError:raise ValueError("Provider returned an invalid delivery date.") from None
def cents(value):
    try:
        d=Decimal(str(value))*100
        if not d.is_finite() or d<0 or d!=d.to_integral_value() or d>10**12:raise ValueError
        return int(d)
    except (InvalidOperation,ValueError):raise ValueError("Provider returned an invalid INR amount.") from None
def shopify_orders(shop,token,from_date,to_date,cod_gateways,fetch=request_json):
    shop=shop.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}\.myshopify\.com",shop):raise ValueError("Use your exact myshopify.com domain, without https:// or any path.")
    start=date.fromisoformat(from_date);end=date.fromisoformat(to_date)
    if start>end or (end-start).days>366:raise ValueError("Choose an order creation date range of at most 366 days.")
    if not token.strip():raise ValueError("Provide a Shopify Admin API access token.")
    gateway_keys={g.strip().lower() for g in cod_gateways.split(",") if g.strip()}
    if not gateway_keys:raise ValueError("Specify the exact COD gateway names used by your store.")
    prepaid={"shopify payments","shopify_payments","paypal","paypal express checkout","razorpay","cashfree","payu","stripe","upi","credit card","card","paytm","phonepe"}
    query="""query Orders($cursor:String,$query:String!){orders(first:50,after:$cursor,query:$query,sortKey:CREATED_AT){nodes{name test cancelledAt paymentGatewayNames currentTotalPriceSet{shopMoney{amount currencyCode}} fulfillments{displayStatus deliveredAt trackingInfo{number}}} pageInfo{hasNextPage endCursor}}}"""
    url=f"https://{shop}/admin/api/2026-10/graphql.json"
    cursor=None;seen=set();orders=[];shipments=[];warnings=[];counts={"excluded":0,"no_tracking":0,"unknown_delivery":0}
    for p in range(10):
        payload=fetch(url,{"X-Shopify-Access-Token":token.strip()},{"query":query,"variables":{"cursor":cursor,"query":f"created_at:>='{start.isoformat()}T00:00:00+05:30' created_at:<='{end.isoformat()}T23:59:59+05:30'"}})
        if payload.get("errors"):raise ValueError("Shopify returned GraphQL errors. Verify API version, read_orders permission and fulfillment access.")
        try: group=payload["data"]["orders"];nodes=group["nodes"];page=group["pageInfo"]
        except (KeyError,TypeError):raise ValueError("Unexpected Shopify response format.") from None
        for n in nodes:
            name=str(n.get("name") or "").strip().upper()
            gateways={str(g).strip().lower() for g in n.get("paymentGatewayNames") or []}
            money=n.get("currentTotalPriceSet",{}).get("shopMoney",{})
            if n.get("test") or n.get("cancelledAt") or money.get("currencyCode")!="INR" or not name:
                counts["excluded"]+=1;continue
            if gateways and gateways<=gateway_keys:method="cod"
            elif gateways and gateways<=prepaid:method="prepaid"
            else:counts["excluded"]+=1;continue
            orders.append({"order_id":name,"amount_cents":cents(money.get("amount")),"payment_method":method})
            tracks=[]
            for f in n.get("fulfillments") or []:
                for t in f.get("trackingInfo") or []:
                    if t.get("number"):tracks.append((str(t["number"]).strip().upper(),f))
            if not tracks:counts["no_tracking"]+=1
            for awb,f in tracks:
                status=str(f.get("displayStatus") or "").upper()
                d=day(f.get("deliveredAt"))
                if status=="DELIVERED" and d:state="delivered"
                elif status in ("CANCELED","CANCELLED"):state="cancelled";d=""
                elif status in ("IN_TRANSIT","OUT_FOR_DELIVERY","PICKED_UP","CONFIRMED","ATTEMPTED_DELIVERY","NOT_DELIVERED"):state="in_transit";d=""
                else:state="pending";d="";counts["unknown_delivery"]+=1
                shipments.append({"order_id":name,"awb":awb,"shipment_status":state,"delivered_date":d})
        if not page.get("hasNextPage"):break
        cursor=page.get("endCursor")
        if not cursor or cursor in seen:raise ValueError("Shopify pagination did not advance.")
        seen.add(cursor)
    else:raise ValueError("More than 500 orders in this range. Choose a smaller date range to avoid incomplete totals.")
    if not orders:raise ValueError("No supported INR orders found. Verify access, date range and COD gateway names.")
    if counts["excluded"]:warnings.append(f"{counts['excluded']} orders skipped (cancelled, test, non-INR, missing ID, or unknown/mixed gateway).")
    if counts["no_tracking"]:warnings.append(f"{counts['no_tracking']} orders lack tracking numbers and will be flagged as no shipment.")
    if counts["unknown_delivery"]:warnings.append(f"{counts['unknown_delivery']} tracking entries lack reliable delivered status/date and remain pending.")
    warnings.append("Current Shopify totals and fulfillment state are not historical snapshots. Confirm refunds, split shipments and COD collectible amounts. Order names must match your courier report; no remittance data was fetched.")
    out=clean_data({"orders":orders,"shipments":shipments,"remittances":[]})
    return {"data":out,"warnings":warnings,"provider":"Shopify live","fetched_at":datetime.now(timezone.utc).isoformat()}
def shiprocket_tracking(rows,token,fetch=request_json):
    if not token.strip():raise ValueError("Provide an authorized Shiprocket bearer token.")
    if not rows or len(rows)>50:raise ValueError("Stage 1–50 shipment rows for live Shiprocket tracking. For bigger files use CSV.")
    rows=clean_data({"orders":[],"shipments":rows,"remittances":[]})["shipments"]
    updates=[];warnings=[];cache={}
    for r in rows:
        awb=r["awb"]
        if not re.fullmatch(r"[A-Z0-9_-]{1,80}",awb):raise ValueError("AWB contains unsupported characters.")
        if awb not in cache:
            payload=fetch("https://apiv2.shiprocket.in/v1/external/courier/track/awb/"+urllib.parse.quote(awb,safe=""),{"Authorization":"Bearer "+token.strip()})
            if isinstance(payload,list) and len(payload)==1:payload=payload[0]
            track=payload.get("tracking_data") if isinstance(payload,dict) else None
            if not track and isinstance(payload,dict):track=payload.get(awb,{}).get("tracking_data")
            if not isinstance(track,dict) or track.get("track_status") not in (1,"1"):raise ValueError(f"No confirmed tracking response for {awb}. No updates staged.")
            matching=[t for t in track.get("shipment_track",[]) if str(t.get("awb_code","")).upper()==awb]
            if len(matching)!=1:raise ValueError(f"Ambiguous or missing tracking record for {awb}. No updates staged.")
            t=matching[0];code=str(track.get("shipment_status"));d=day(t.get("delivered_date"))
            if code=="7":
                if not d:raise ValueError(f"AWB {awb} is delivered but has no confirmed delivery date.")
                state="delivered"
            elif code in {"9","10","14","40","41","46"}:state="rto";d=""
            elif code in {"8","45"}:state="cancelled";d=""
            elif code in {"6","17","18","19","22","38","42","49","50","51","54","55","56","57"}:state="in_transit";d=""
            elif code=="21":state="undelivered";d=""
            else:state="pending";d="";warnings.append(f"{awb}: unhandled tracking status {code}; excluded from delivered COD totals.")
            cache[awb]=(state,d)
        state,d=cache[awb]
        updates.append({**r,"shipment_status":state,"delivered_date":d})
    warnings.append("Shiprocket tracking supplies delivery evidence only. Upload the actual COD remittance CSV separately.")
    return {"shipments":updates,"warnings":warnings,"provider":"Shiprocket live","fetched_at":datetime.now(timezone.utc).isoformat()}
