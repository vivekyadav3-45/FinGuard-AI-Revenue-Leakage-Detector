"""Generate evidence-based, review-only dispute drafts from the saved audit."""
from decimal import Decimal
def money(c):return f"INR {Decimal(c)/100:,.2f}"
def draft(audit,company,recipient,order_ids=None):
    eligible=[r for r in audit["summary"]["rows"] if r["status"] in ("Missing payment","Short payment") and r["difference"] is not None and r["difference"]>0]
    if order_ids is not None:
        selected=set(order_ids)
        eligible=[r for r in eligible if r["order_id"] in selected]
        if set(r["order_id"] for r in eligible)!=selected:raise ValueError("Selection includes an order not eligible for an overdue payment dispute.")
    if not eligible:raise ValueError("No overdue missing or short payments to dispute.")
    total=sum(r["difference"] for r in eligible)
    lines=["DRAFT — FOR HUMAN REVIEW ONLY",f"To: {recipient or 'Courier / settlement support'}",f"From: {company or 'Finance team'}",f"Subject: Request to investigate COD settlement differences as of {audit['asOf']}","","Dear settlement team,","",f"We identified {len(eligible)} delivered COD shipment(s) with potential overdue settlement differences totaling {money(total)} based on the available order, shipment and remittance records.","Please verify the following against your settlement records and confirm any authorized deductions, payment references or corrections.","","Order | AWB | Status | Expected | Received | Difference | Delivery | Due"]
    for r in eligible:
        lines.append(" | ".join([r["order_id"],r["awb"],r["status"],money(r["expected"]),money(r["received"]),money(r["difference"]),r["date"],r["due"]]))
    lines.extend(["",f"Audit date: {audit['asOf']}; configured settlement window: {audit['grace']} calendar days.","The figures are based on the uploaded records, not confirmed losses. Please check contractual fees, refunds, chargebacks, and settlement timing before agreeing to any adjustment.","We request a reconciliation response with the relevant remittance ID and payment date, or the reason for any difference.","","Suggested attachments: source order export, shipment proof, remittance report, FinGuard discrepancy CSV.","","Regards,",company or "Finance team"])
    return {"draft":"\n".join(lines),"count":len(eligible),"total":total}
