import {schemas,parseCSV,loadCSV,csvString} from './engine.js';
const key=s=>String(s??'').trim().toLowerCase().replace(/[^a-z0-9]+/g,'_').replace(/^_|_$/g,'');
const extras={
 order_id:['order_no','order_ref','order_reference','merchant_order_id','external_order_id','order_name','shopify_name','channel_order_id','invoice_order_no','order_identifier'],
 amount:['cod_value','cod_collectible','cod_payable','cod_total','net_paid','net_remitted','paid_amount','settlement_amount','net_settlement','total_price','order_value','collected_amount','amount_inr','remitted_amount','net_amount'],
 payment_method:['payment_gateway','mode_of_payment','payment','payment_status_mode','payment_method_name','payment_method_type','payment_gateway_name','payment_channel'],
 awb:['waybill','waybill_no','waybill_number','airway_bill','airway_bill_number','awb_code','awb_no','consignment_no','docket_number','tracking_no','shipment_tracking_number'],
 shipment_status:['current_status','shipment_state','shipment_delivery_status','order_delivery_status','fulfillment_status','courier_status','delivery_state'],
 delivered_date:['actual_delivery_date','delivered_on','delivery_timestamp','delivered_timestamp','actual_delivered_date','delivery_completed_on','delivery_time','date_delivered'],
 remittance_id:['remittance_ref','remittance_reference','settlement_reference','payment_reference','transaction_reference','utr_line_id','remittance_line_id','transfer_line_id'],
 remittance_date:['remitted_on','settled_at','settlement_timestamp','remitted_date','paid_on','transfer_date','payment_timestamp','credited_on']
};
const editDistance=(a,b)=>{let row=Array.from({length:b.length+1},(_,i)=>i);for(let i=1;i<=a.length;i++){let next=[i];for(let j=1;j<=b.length;j++)next[j]=Math.min(next[j-1]+1,row[j]+1,row[j-1]+(a[i-1]!==b[j-1]));row=next}return row[b.length]};
const similarity=(a,b)=>1-editDistance(a,b)/Math.max(1,a.length,b.length);
export function suggestMapping(type,raw){
 const records=parseCSV(raw),headers=records.shift(),schema=schemas[type];
 if(headers.length>200||records.length>100000)throw Error('Limit: 200 columns and 100,000 rows.');
 const options={};const mapping={};
 for(const f of schema.fields){
  const aliases=[f,...schema.aliases[f]||[],...extras[f]||[]].map(key);
  const ranks=headers.map((h,index)=>{let k=key(h),score=aliases.includes(k)?1:Math.max(...aliases.map(a=>similarity(k,a)));return {index,score}}).sort((a,b)=>b.score-a.score);
  const top=ranks[0],second=ranks[1];const reliable=top&&top.score>=.76&&(!second||top.score-second.score>=.08);
  options[f]={score:top?top.score:0,kind:top?.score===1?'exact alias':'similar header',choice:reliable?top.index:-1};
  mapping[f]=options[f].choice;
 }
 const used=Object.values(mapping).filter(i=>i>=0);
 for(const f of schema.fields)if(mapping[f]>=0&&used.filter(i=>i===mapping[f]).length>1){mapping[f]=-1;options[f].choice=-1}
 return {headers,records,mapping,options};
}
function normalizeDate(value,format){
 const s=value.trim(); if(!s)return s;
 if(/^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}.*)?$/.test(s))return s.slice(0,10);
 const m=s.match(/^(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{4})(?:\s+\d{1,2}:\d{2}.*)?$/);
 if(!m||format==='iso')return s;
 const day=format==='dmy'?m[1]:m[2],month=format==='dmy'?m[2]:m[1];
 return m[3]+'-'+month.padStart(2,'0')+'-'+day.padStart(2,'0');
}
function normalizeValue(field,v,format){
 let s=String(v??'').trim();
 if(field==='amount')s=s.replace(/^INR\s*/i,'').replace(/^Rs\.?\s*/i,'');
 if(field.endsWith('_date'))s=normalizeDate(s,format);
 if(field==='payment_method'){const k=key(s);if(['cash_on_delivery_cod','cod_cash_on_delivery','cash_on_delivery','cash_on_deliver','cashondelivery','cash_on_delivery_cash','cod'].includes(k))return 'cod';if(['pre_paid','prepaid_order','paid_online','online_payment','digital_payment'].includes(k))return 'prepaid';}
 if(field==='shipment_status'){const k=key(s);if(['delivery_successful','successfully_delivered','delivered_successfully','delivery_completed','delivery_complete'].includes(k))return 'delivered';if(['rto_delivered','returned_to_origin','return_to_origin'].includes(k))return 'rto';if(['intransit','picked_up','dispatched'].includes(k))return 'in_transit';}
 return s;
}
export function applyMapping(type,review,mapping,format='iso'){
 const fields=schemas[type].fields,indices=fields.map(f=>Number(mapping[f]));
 if(indices.some(i=>!Number.isInteger(i)||i<0||i>=review.headers.length)||new Set(indices).size!==indices.length)throw Error('Select a different source column for every required field.');
 const rows=review.records.map((r,i)=>{if(r.length!==review.headers.length)throw Error('Row '+(i+2)+': wrong number of source columns');return Object.fromEntries(fields.map((f,j)=>[f,normalizeValue(f,r[indices[j]],format)]))});
 // Input CSV encoding, not the export-oriented spreadsheet formula escaping.
 // Strict validation still rejects unknown status, invalid amounts, and missing IDs.
 const quote=v=>'"'+String(v??'').replace(/"/g,'""')+'"';
 const mapped=[fields.map(quote).join(','),...rows.map(r=>fields.map(f=>quote(r[f])).join(','))].join('\r\n');
 return loadCSV(type,mapped);
}
