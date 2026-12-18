"""Optional local Ollama rephrasing. No external service or API key."""
import os,json,urllib.request
def explain(question,grounded):
    model=os.getenv("OLLAMA_MODEL","").strip()
    if not model: return grounded,"Grounded rule-based assistant"
    try:
        payload={"model":model,"stream":False,"messages":[{"role":"system","content":"Explain the provided verified reconciliation facts concisely. Do not invent transactions, amounts, causes, financial advice or new calculations. If unsupported, say so."},{"role":"user","content":f"Question: {question}\nVerified answer: {grounded}"}],"options":{"temperature":0}}
        req=urllib.request.Request("http://127.0.0.1:11434/api/chat",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
        # Ignore external proxy variables: only the local optional model is contacted.
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req,timeout=20) as r:
            wording=json.load(r)["message"]["content"].strip()
        if wording:
            # Always retain verified figures for comparison.
            return grounded+"\n\nLocal model explanation (verify against the facts above): "+wording,"Grounded rules + optional local Ollama"
    except Exception:
        return grounded+"\n\nLocal model unavailable; showing verified rule-based answer.","Grounded rule-based fallback"
    return grounded,"Grounded rule-based assistant"
