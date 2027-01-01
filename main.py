import re, io, json, os, sqlite3, time, zipfile
from datetime import datetime, timezone
from contextlib import closing
from fastapi import FastAPI, HTTPException, UploadFile, Request
from fastapi.responses import Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
import pdfplumber
from docx import Document
from jobs import sample_jobs, rank, skills
from india import discover, is_indian
import asyncio

app = FastAPI()
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
db = os.getenv("JOB_DB", "orbit.db")
demo = "Backend engineer Python APIs SQL AWS Docker payment transaction processing. Software engineer Java Algorithms search distributed services. Full stack React TypeScript Node.js JavaScript Git CSS."
statuses = [
    "Saved",
    "Applied",
    "OA Scheduled",
    "Interview Scheduled",
    "Selected",
    "Rejected",
]
with closing(sqlite3.connect(db)) as conn:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,data TEXT);
    CREATE TABLE IF NOT EXISTS applications(id TEXT PRIMARY KEY,status TEXT,notes TEXT,saved INTEGER);
    CREATE TABLE IF NOT EXISTS history(id TEXT,old TEXT,status TEXT,stamp TEXT);
    """)
    conn.commit()


@app.middleware("http")
async def origin(request: Request, call_next):
    if request.method == "POST" and request.headers.get(
        "origin", str(request.base_url).rstrip("/")
    ) != str(request.base_url).rstrip("/"):
        return JSONResponse({"detail": "Invalid origin"}, 403)
    return await call_next(request)


def store(**items):
    with closing(sqlite3.connect(db)) as con, con:
        con.executemany("INSERT OR REPLACE INTO settings VALUES (?,?)", items.items())


def parse_sections(text):
    parts = re.split(
        r"(?im)^\s*(education|(?:work |professional )?experience|projects|skills|certifications|summary)\s*:?\s*$",
        text,
    )
    return {
        title.title(): body.strip()
        for title, body in zip(parts[1::2], parts[2::2])
        if body.strip()
    }


@app.get("/api/state")
def state():
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        prefs = dict(con.execute("select * from settings"))
        live = [json.loads(row[0]) for row in con.execute("select data from jobs")]
        apps = {r["id"]: dict(r) for r in con.execute("select * from applications")}
        history = [
            dict(r) for r in con.execute("select * from history order by rowid desc")
        ]
    resume = prefs.get("resume", demo)
    live = [j for j in live if is_indian(j)]
    last = float(prefs.get("india_refresh", 0))
    for j in live:
        j["archived"] = j.get("batch") != last
    jobs = live or sample_jobs()
    for j in live:
        try:
            j["hours"] = max(
                0,
                int(
                    (
                        time.time()
                        - datetime.fromisoformat(j["posted"])
                        .replace(tzinfo=timezone.utc)
                        .timestamp()
                    )
                    / 3600
                ),
            )
        except ValueError:
            j["hours"] = None
    return dict(
        name=prefs.get("name", "Prakhar Singh"),
        filename=prefs.get("filename", "Sample resume"),
        resume=resume,
        sections=parse_sections(resume),
        skills=skills(resume),
        jobs=rank(resume, jobs),
        refreshed=last,
        apps=apps,
        history=history,
        statuses=statuses,
        ai=bool(os.getenv("ANTHROPIC_API_KEY")),
        google=bool(
            os.getenv("GOOGLE_CLIENT_ID")
            and os.getenv("GOOGLE_CLIENT_SECRET")
            and os.getenv("TOKEN_KEY")
        ),
        connected="token" in prefs,
    )


refresh_lock = asyncio.Lock()


@app.post("/api/discover")
async def refresh():
    async with refresh_lock:
        return await refresh_india()


async def refresh_india():
    with closing(sqlite3.connect(db)) as con:
        last = con.execute(
            "select value from settings where key='india_refresh'"
        ).fetchone()
        if last and time.time() - float(last[0]) < 3600:
            return {"cached": True}
    jobs = await discover()
    if not jobs:
        raise HTTPException(
            503,
            "No India listings could be verified. Previous results are still available.",
        )
    with closing(sqlite3.connect(db)) as con, con:
        stamp = time.time()
        for job in jobs:
            job["batch"] = stamp
        con.execute(
            "insert or replace into settings values ('india_refresh',?)", (str(stamp),)
        )
        con.execute("delete from jobs where id not in (select id from applications)")
        con.executemany(
            "insert or replace into jobs values(?,?)",
            [(j["id"], json.dumps(j)) for j in jobs],
        )
    return {"count": len(jobs)}


@app.post("/api/upload")
def upload(file: UploadFile):
    raw = file.file.read(8000001)
    if len(raw) > 8000000:
        raise HTTPException(400, "Choose a file under 8 MB.")
    stream = io.BytesIO(raw)
    try:
        if file.filename.lower().endswith(".pdf"):
            with pdfplumber.open(stream) as pdf:
                text = "\n".join(p.extract_text() or "" for p in pdf.pages[:30])
        elif file.filename.lower().endswith(".docx"):
            with zipfile.ZipFile(stream) as archive:
                if sum(f.file_size for f in archive.infolist()) > 30000000:
                    raise ValueError()
            doc = Document(stream)
            text = "\n".join(
                [p.text for p in doc.paragraphs]
                + [c.text for t in doc.tables for r in t.rows for c in r.cells]
            )
        else:
            text = raw.decode()
        if len(text.strip()) < 10:
            raise ValueError()
    except Exception:
        raise HTTPException(400, "Use a text-based PDF, DOCX or TXT resume.")
    store(resume=text[:60000], filename=file.filename)


class Change(BaseModel):
    id: str
    status: str | None = None
    notes: str | None = None
    saved: bool | None = None
    previous: str = ""
    approved: bool = False


@app.post("/api/change")
def change(data: Change):
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        old, notes, saved = con.execute(
            "select status,notes,saved from applications where id=?", (data.id,)
        ).fetchone() or ("", "", 0)
        if data.previous != old:
            raise HTTPException(
                409, "Status changed in another window. Refresh and try again."
            )
        if data.saved is not None:
            saved = data.saved
        new = data.status if data.status is not None else old
        if not new and saved:
            new = "Saved"
        if new == "Saved" and data.saved is False:
            new = ""
        if new == "Saved":
            saved = True
        if new != old:
            if not data.approved or new not in statuses + [""]:
                raise HTTPException(400, "Confirm the status change first.")
            con.execute(
                "insert into history values(?,?,?,?)",
                (data.id, old, new, datetime.now().isoformat(timespec="minutes")),
            )
        con.execute(
            "insert or replace into applications values(?,?,?,?)",
            (data.id, new, notes if data.notes is None else data.notes, saved),
        )


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=70)


@app.post("/api/profile")
def profile(data: Profile):
    store(name=data.name)


class Draft(BaseModel):
    text: str


@app.post("/api/export")
def export(data: Draft):
    doc = Document()
    for line in data.text.splitlines():
        doc.add_paragraph(line)
    stream = io.BytesIO()
    doc.save(stream)
    return Response(
        stream.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


from assistant import install

install(app, state, store, db)
app.mount("/", StaticFiles(directory="dist", html=True))
