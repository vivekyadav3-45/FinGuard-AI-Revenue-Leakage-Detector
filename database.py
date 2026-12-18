"""SQLite by default, optional PostgreSQL via DATABASE_URL."""
import os,sqlite3,json,uuid
from pathlib import Path
from contextlib import contextmanager
DB_URL=os.getenv("DATABASE_URL","")
DB_PATH=Path(os.getenv("FINGUARD_DB",str(Path(__file__).parent/"data"/"finguard.db")))
@contextmanager
def connect():
    if DB_URL:
        import psycopg
        conn=psycopg.connect(DB_URL)
    else:
        DB_PATH.parent.mkdir(parents=True,exist_ok=True)
        conn=sqlite3.connect(DB_PATH,timeout=15)
    try:
        yield conn
        conn.commit()
    except:
        conn.rollback();raise
    finally: conn.close()
def execute(conn,sql,params=()):
    cur=conn.cursor()
    cur.execute(sql.replace("?","%s") if DB_URL else sql,params)
    return cur
def init():
    with connect() as c:
        execute(c,"CREATE TABLE IF NOT EXISTS workspaces (id TEXT PRIMARY KEY, name TEXT NOT NULL)")
        execute(c,"CREATE TABLE IF NOT EXISTS audits (workspace_id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        execute(c,"INSERT INTO workspaces(id,name) VALUES (?,?) ON CONFLICT (id) DO NOTHING",("demo","Demo company"))
def workspaces():
    with connect() as c: return [dict(id=x[0],name=x[1]) for x in execute(c,"SELECT id,name FROM workspaces ORDER BY name").fetchall()]
def create(name):
    i=uuid.uuid4().hex
    with connect() as c: execute(c,"INSERT INTO workspaces(id,name) VALUES (?,?)",(i,name))
    return dict(id=i,name=name)
def exists(i):
    with connect() as c: return execute(c,"SELECT 1 FROM workspaces WHERE id=?",(i,)).fetchone() is not None
def get(i):
    with connect() as c:
        row=execute(c,"SELECT payload FROM audits WHERE workspace_id=?",(i,)).fetchone()
    return json.loads(row[0]) if row else None
def save(i,payload):
    with connect() as c: execute(c,"INSERT INTO audits(workspace_id,payload) VALUES (?,?) ON CONFLICT (workspace_id) DO UPDATE SET payload=excluded.payload",(i,json.dumps(payload,separators=(",",":"))))
