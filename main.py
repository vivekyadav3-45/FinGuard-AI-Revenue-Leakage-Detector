from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictInt, SecretStr
from typing import Any
import database
from reconciliation import clean_data,reconcile
from insights import analyze,answer
from local_llm import explain
from disputes import draft
from integrations import shopify_orders,shiprocket_tracking

@asynccontextmanager
async def lifespan(app):
    database.init()
    yield
app=FastAPI(title="FinGuard AI API",version="3.0.0",lifespan=lifespan)
class Workspace(BaseModel):
    name:str=Field(min_length=1,max_length=80)
class Audit(BaseModel):
    data:dict[str,Any]
    as_of:str
    grace:StrictInt=Field(ge=0,le=90)
    mode:str="upload"
class Question(BaseModel):
    question:str=Field(min_length=1,max_length=500)
def require(i):
    if not database.exists(i): raise HTTPException(404,"Workspace not found")
@app.get("/api/health")
def health(): return {"status":"ok","database":"postgresql" if database.DB_URL else "sqlite"}
@app.get("/api/workspaces")
def list_workspaces(): return database.workspaces()
@app.post("/api/workspaces",status_code=201)
def create_workspace(body:Workspace):
    name=body.name.strip()
    if not name: raise HTTPException(422,"Workspace name cannot be blank")
    return database.create(name)
@app.get("/api/workspaces/{i}/audit")
def get_audit(i:str):
    require(i)
    return database.get(i)
@app.post("/api/workspaces/{i}/audit")
def audit(i:str,body:Audit):
    require(i)
    try:
        data=clean_data(body.data)
        summary=reconcile(data,body.as_of,body.grace)
        result={"data":data,"asOf":body.as_of,"grace":body.grace,"mode":"demo" if body.mode=="demo" else "upload","summary":summary,"insights":analyze(summary,body.as_of)}
        database.save(i,result)
        return result
    except (ValueError,OverflowError) as e: raise HTTPException(422,str(e))
@app.post("/api/workspaces/{i}/ask")
def ask(i:str,body:Question):
    require(i)
    a=database.get(i)
    if not a: raise HTTPException(409,"Run an audit first")
    grounded=answer(body.question,a["summary"],a["asOf"],a["insights"])
    wording,method=explain(body.question,grounded)
    return {"answer":wording,"method":method}
class Dispute(BaseModel):
    recipient:str=Field(default="",max_length=160)
    order_ids:list[str]|None=None
class ShopifyRequest(BaseModel):
    shop:str=Field(max_length=100)
    token:SecretStr
    from_date:str
    to_date:str
    cod_gateways:str=Field(default="Cash on Delivery (COD),cash on delivery,COD",max_length=500)
class ShiprocketRequest(BaseModel):
    token:SecretStr
    shipments:list[dict]
@app.post("/api/workspaces/{i}/dispute")
def dispute(i:str,body:Dispute):
    require(i)
    a=database.get(i)
    if not a:raise HTTPException(409,"Run an audit first")
    company=next((w["name"] for w in database.workspaces() if w["id"]==i),"Finance team")
    try:return draft(a,company,body.recipient,body.order_ids)
    except ValueError as e:raise HTTPException(422,str(e))
@app.post("/api/integrations/shopify")
def shopify(body:ShopifyRequest):
    try:return shopify_orders(body.shop,body.token.get_secret_value(),body.from_date,body.to_date,body.cod_gateways)
    except ValueError as e:raise HTTPException(422,str(e))
@app.post("/api/integrations/shiprocket")
def shiprocket(body:ShiprocketRequest):
    try:return shiprocket_tracking(body.shipments,body.token.get_secret_value())
    except ValueError as e:raise HTTPException(422,str(e))
app.mount("/",StaticFiles(directory=Path(__file__).parent/"dist",html=True),name="web")
