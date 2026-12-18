export const schemas = {
 orders:{label:'Shopify orders',fields:['order_id','amount','payment_method'],aliases:{order_id:['name','order','shopify_order_id','order_number'],amount:['total','total_amount','order_total','expected_amount'],payment_method:['payment_mode','payment_type','gateway']}},
 shipments:{label:'Shipment records',fields:['order_id','awb','shipment_status','delivered_date'],aliases:{order_id:['order','shopify_order_id','order_number'],awb:['awb_number','aws','tracking_number','tracking_id'],shipment_status:['status','delivery_status'],delivered_date:['delivery_date','delivered_at']}},
 remittances:{label:'COD remittances',fields:['remittance_id','awb','amount','remittance_date'],aliases:{remittance_id:['transaction_id','payment_id','settlement_id'],awb:['awb_number','aws','tracking_number'],amount:['received_amount','cod_amount','remittance_amount'],remittance_date:['date','settlement_date','payment_date']}}
};
const key=s=>String(s??'').trim().toLowerCase().replace(/[^a-z0-9]+/g,'_').replace(/^_|_$/g,'');
const id=s=>String(s??'').trim().toUpperCase();
const validDate=s=>/^\d{4}-\d{2}-\d{2}$/.test(s)&&!isNaN(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;
const cents=s=>{let x=String(s??'').trim().replace(/^₹\s*/,'');if(/^\d{1,3}(,\d{3})+(\.\d{1,2})?$/.test(x)||/^\d{1,3}(,\d{2})*,\d{3}(\.\d{1,2})?$/.test(x))x=x.replace(/,/g,'');if(!/^\d+(\.\d{1,2})?$/.test(x))return null;let n=Math.round(Number(x)*100);return Number.isSafeInteger(n)&&n<=1e12?n:null};
export function parseCSV(raw){
 const rows=[];let row=[],cell='',q=false,closed=false;
 raw=raw.replace(/^\uFEFF/,'');
 for(let i=0;i<raw.length;i++){let c=raw[i];if(q){if(c==='"'){if(raw[i+1]==='"'){cell+='"';i++}else{q=false;closed=true}}else cell+=c;continue}
 if(closed&&c!==','&&c!=='\n'&&c!=='\r')throw Error('Unexpected character after closing quote.');
 if(c==='"'){if(cell)throw Error('Unexpected quote in unquoted field.');q=true}else if(c===','){row.push(cell);cell='';closed=false}else if(c==='\n'||c==='\r'){if(c==='\r'&&raw[i+1]==='\n')i++;row.push(cell);if(row.some(v=>v.trim()))rows.push(row);row=[];cell='';closed=false}else cell+=c}
 if(q)throw Error('Unclosed quoted field.');row.push(cell);if(row.some(v=>v.trim()))rows.push(row);
 if(!rows.length)throw Error('CSV is empty.');return rows;
}
export function loadCSV(type,raw){
 const rows=parseCSV(raw),header=rows.shift().map(key),schema=schemas[type];
 if(new Set(header).size!==header.length)throw Error('Duplicate column names.');
 const indexes=schema.fields.map(f=>{let m=[f,...(schema.aliases[f]||[])].map(v=>header.indexOf(v)).filter(i=>i>=0);if(m.length>1)throw Error('Ambiguous columns for '+f);if(!m.length)throw Error('Missing column: '+f);return m[0]});
 const data=[],errors=[];
 rows.forEach((r,i)=>{if(r.length!==header.length){errors.push('Row '+(i+2)+': wrong number of columns');return}let d=Object.fromEntries(schema.fields.map((f,j)=>[f,r[indexes[j]].trim()]));
 let err=[];for(const f of ['order_id','awb','remittance_id'])if(f in d){d[f]=id(d[f]);if(!d[f])err.push(f+' is required')}
 if('amount'in d){d.amount_cents=cents(d.amount);if(d.amount_cents===null)err.push('amount must be a non-negative INR value (max 2 decimal places)')}
 if(type==='orders'){d.payment_method=key(d.payment_method);if(['cash_on_delivery','cash_on_deliver'].includes(d.payment_method))d.payment_method='cod';if(!['cod','prepaid','online','card','upi','bank_transfer','paid'].includes(d.payment_method))err.push('payment_method must be COD or a recognized prepaid method')}
 if(type==='shipments'){d.shipment_status=key(d.shipment_status);if(d.shipment_status==='returned_to_origin')d.shipment_status='rto';if(!['delivered','rto','returned','in_transit','pending','cancelled','shipped','undelivered','out_for_delivery'].includes(d.shipment_status))err.push('unknown shipment_status');if(d.shipment_status==='delivered'&&!validDate(d.delivered_date)||d.delivered_date&&!validDate(d.delivered_date))err.push('delivered_date must be YYYY-MM-DD for delivered shipments')}
 if(type==='remittances'&&!validDate(d.remittance_date))err.push('remittance_date must be YYYY-MM-DD');
 if(err.length)errors.push('Row '+(i+2)+': '+err.join('; '));else data.push(d)});
 if(errors.length)throw Error(errors.slice(0,8).join('\n')+(errors.length>8?'\n…and '+(errors.length-8)+' more errors.':''));return data;
}
const group=(arr,k)=>{let m=new Map;for(let r of arr){let v=r[k];if(!m.has(v))m.set(v,[]);m.get(v).push(r)}return m};
const plusDays=(date,n)=>new Date(Date.parse(date)+n*86400000).toISOString().slice(0,10);
export function reconcile(data,asOf,grace){
 if(!validDate(asOf)||!Number.isInteger(grace)||grace<0||grace>90)throw Error('Choose a valid audit date and settlement window (0–90 days).');
 const orders=group(data.orders,'order_id'),ship=group(data.shipments,'order_id'),awb=group(data.shipments,'awb'),rem=group(data.remittances.filter(r=>r.remittance_date<=asOf),'remittance_id'),payments=new Map,blocked=new Set,issues=[],results=[];
 const issue=(status,order_id,awb,notes,amount_cents=0)=>issues.push({status,order_id,awb,expected:null,received:null,difference:null,due:'',date:'',notes,duplicate_amount:amount_cents});
 for(const [rid,rs] of rem){let first=rs[0],same=rs.every(r=>r.awb===first.awb&&r.amount_cents===first.amount_cents&&r.remittance_date===first.remittance_date);
 if(rs.length>1){issue(same?'Duplicate payment':'Conflicting payment ID','',first.awb,rid+' occurs '+rs.length+' times. '+(same?'Counted once.':'All conflicting records excluded.'),same?first.amount_cents*(rs.length-1):0)}
 if(!same){rs.forEach(r=>blocked.add(r.awb));continue}
 if(!payments.has(first.awb))payments.set(first.awb,[]);payments.get(first.awb).push(first);}
 for(const [oid,os] of orders){let o=os[0],ss=ship.get(oid)||[],s=ss[0],p=s?payments.get(s.awb)||[]:[],received=p.reduce((a,r)=>a+r.amount_cents,0);
 let r={order_id:oid,awb:s?.awb||'',expected:null,received:null,difference:null,date:s?.delivered_date||'',due:'',status:'',notes:''};
 if(os.length!==1||ss.length>1||s&&awb.get(s.awb).length>1){r.status='Mapping conflict';r.notes='Duplicate order or ambiguous shipment/AWB. Excluded from totals.'}
 else if(!s){r.status='No shipment';r.notes='Order has no matching shipment; verify mapping.'}
 else if(blocked.has(s.awb)){r.status='Conflicting payment ID';r.notes='Conflicting remittance references; excluded from totals.'}
 else if(o.payment_method!=='cod'){r.status='Prepaid';r.notes='Outside COD reconciliation scope.';if(received)issue('Unexpected remittance',oid,s.awb,'Payment for prepaid order: '+(received/100).toFixed(2))}
 else if(s.shipment_status!=='delivered'||s.delivered_date>asOf){r.status=s.delivered_date>asOf?'Future delivery':'Not delivered';r.notes='No COD expected as of audit date. '+s.shipment_status;if(received)issue('Unexpected remittance',oid,s.awb,'Payment for non-delivered order: '+(received/100).toFixed(2))}
 else {r.expected=o.amount_cents;r.received=received;r.difference=r.expected-received;r.due=plusDays(s.delivered_date,grace);if(r.difference===0){r.status='Matched';r.notes='Expected and received amounts match.'}else if(r.difference<0){r.status='Overpaid';r.notes='Received exceeds expected; investigate excess.'}else if(r.due>=asOf){r.status='Awaiting settlement';r.notes='Within configured settlement window.'}else if(received===0){r.status='Missing payment';r.notes='Overdue with no remittance recorded.'}else{r.status='Short payment';r.notes='Overdue partial settlement; verify authorized deductions.'}}
 results.push(r);
 }
 for(const [oid,ss] of ship)if(!orders.has(oid))ss.forEach(s=>issue('Unmatched shipment',oid,s.awb,'Shipment has no corresponding order.'));
 for(const [a,ps] of payments)if(!awb.has(a))issue('Unmatched remittance','',a,'Payment AWB absent from shipments; received ₹'+(ps.reduce((t,p)=>t+p.amount_cents,0)/100).toFixed(2));
 const all=[...results,...issues],eligible=results.filter(r=>r.expected!==null),risk=eligible.filter(r=>['Missing payment','Short payment'].includes(r.status)),sum=(a,k)=>a.reduce((t,r)=>t+(r[k]||0),0);
 return {rows:all,expected:sum(eligible,'expected'),received:sum(eligible,'received'),risk:sum(risk,'difference'),pending:sum(eligible.filter(r=>r.status==='Awaiting settlement'),'difference'),matched:eligible.filter(r=>r.status==='Matched').length,eligible:eligible.length,duplicates:issues.filter(r=>r.status==='Duplicate payment').length,excluded:results.length-eligible.length,riskCount:risk.length};
}
export const demoDate='2026-12-18';
export function demoData(){
 const orders=[],shipments=[],remittances=[];let next=1;
 for(let m=7;m<=12;m++)for(let i=0;i<14;i++){let no=String(next++).padStart(4,'0'),order_id='ORD-'+no,awb='AWB'+no,amount=(1200+(i*173+m*91)%2400)*100,date='2026-'+String(m).padStart(2,'0')+'-'+String(i+2).padStart(2,'0');
 let status=i===12?'rto':i===13?'in_transit':'delivered',method=i===11?'prepaid':'cod';
 orders.push({order_id,amount:(amount/100).toFixed(2),amount_cents:amount,payment_method:method});
 shipments.push({order_id,awb,shipment_status:status,delivered_date:status==='delivered'?date:''});
 if(status==='delivered'&&method==='cod'&&i!==3&&!(m===12&&i===10)){let paid=i===7?amount-25000:amount,remittance_date=plusDays(date,2);if(m===12&&i===9)paid+=10000;const r={remittance_id:'REM-'+no,awb,amount:(paid/100).toFixed(2),amount_cents:paid,remittance_date};remittances.push(r);if(i===5&&m%2===0)remittances.push({...r})}}
 return {orders,shipments,remittances};
}
function safeCell(v){let x=String(v??'');if(/^[\t\r\n ]*[=+\-@]/.test(x)&&!/^[-]?\d+(\.\d+)?$/.test(x))x="'"+x;return '"'+x.replace(/"/g,'""')+'"'}
export function csvString(rows,fields){return [fields.map(safeCell).join(','),...rows.map(r=>fields.map(f=>safeCell(r[f])).join(','))].join('\r\n')}
