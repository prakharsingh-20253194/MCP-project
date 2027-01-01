import json, os, secrets, sqlite3, re
from urllib.parse import urlencode
from datetime import datetime, timedelta
from contextlib import closing
import httpx
from cryptography.fernet import Fernet
from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from mcp.server.fastmcp import FastMCP

gmail = FastMCP("gmail")
calendar = FastMCP("calendar")
token_url = "https://oauth2.googleapis.com/token"
client_id = os.getenv("GOOGLE_CLIENT_ID")
secret = os.getenv("GOOGLE_CLIENT_SECRET")


class Event(BaseModel):
    approved: bool
    start: datetime
    title: str


def checked(res):
    if not res.is_success:
        raise HTTPException(
            502, "Google request failed. Check your account connection and permissions."
        )
    return res.json()


@gmail.tool()
def read_invitations(access_token: str) -> list[dict]:
    """Read interview invitation snippets from Gmail."""
    from dateparser.search import search_dates

    root = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
    with httpx.Client(headers={"Authorization": "Bearer " + access_token}) as client:
        rows = checked(
            client.get(
                root,
                params={
                    "q": 'newer_than:45d {interview assessment "coding test"}',
                    "maxResults": 8,
                },
            )
        )
        items = []
        for row in rows.get("messages", []):
            msg = checked(
                client.get(
                    root + "/" + row["id"],
                    params={"format": "metadata", "metadataHeaders": "Subject"},
                )
            )
            title = next(
                (
                    h["value"]
                    for h in msg["payload"]["headers"]
                    if h["name"].lower() == "subject"
                ),
                "Invitation",
            )
            body = msg.get("snippet", "")
            dates = search_dates(
                body, languages=["en"], settings={"PREFER_DATES_FROM": "future"}
            )
            items.append(
                dict(
                    title=title,
                    body=body,
                    type="assessment"
                    if re.search("assessment|coding test", title + body, re.I)
                    else "interview",
                    start=dates[0][1].strftime("%Y-%m-%dT%H:%M") if dates else "",
                )
            )
        return items


@calendar.tool()
def create_event(access_token: str, event: Event) -> dict:
    """Create an approved one-hour event with a reminder."""
    if not event.approved:
        raise HTTPException(400, "Approval required.")
    return checked(
        httpx.post(
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            headers={"Authorization": "Bearer " + access_token},
            json={
                "summary": event.title,
                "start": {"dateTime": event.start.isoformat()},
                "end": {"dateTime": (event.start + timedelta(hours=1)).isoformat()},
                "reminders": {
                    "useDefault": False,
                    "overrides": [{"method": "popup", "minutes": 30}],
                },
            },
        )
    )


def setup(app, store, db):
    pending = set()

    def cipher():
        if not os.getenv("TOKEN_KEY"):
            raise HTTPException(400, "Set TOKEN_KEY before connecting.")
        return Fernet(os.environ["TOKEN_KEY"].encode())

    def access():
        with closing(sqlite3.connect(db)) as conn:
            row = conn.execute(
                "select value from settings where key='token'"
            ).fetchone()
        if not row:
            raise HTTPException(400, "Connect Google first.")
        return checked(
            httpx.post(
                token_url,
                data={
                    "client_id": client_id,
                    "client_secret": secret,
                    "refresh_token": cipher().decrypt(row[0]).decode(),
                    "grant_type": "refresh_token",
                },
            )
        )["access_token"]

    @app.get("/api/google")
    def connect(request: Request):
        cipher()
        state = secrets.token_urlsafe()
        pending.add(state)
        return RedirectResponse(
            "https://accounts.google.com/o/oauth2/v2/auth?"
            + urlencode(
                dict(
                    client_id=client_id,
                    redirect_uri=str(request.url_for("callback")),
                    response_type="code",
                    access_type="offline",
                    prompt="consent",
                    state=state,
                    scope="https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/calendar.events.owned",
                )
            )
        )

    @app.get("/api/callback")
    def callback(request: Request, state: str, code: str):
        if state not in pending:
            raise HTTPException(400, "Restart connection.")
        pending.remove(state)
        result = checked(
            httpx.post(
                token_url,
                data=dict(
                    code=code,
                    client_id=client_id,
                    client_secret=secret,
                    redirect_uri=str(request.url_for("callback")),
                    grant_type="authorization_code",
                ),
            )
        )
        store(token=cipher().encrypt(result["refresh_token"].encode()))
        return RedirectResponse("/")

    @app.get("/api/emails")
    def emails():
        return read_invitations(access())

    @app.post("/api/event")
    def event(data: Event):
        return create_event(access(), data)


if __name__ == "__main__":
    import sys

    (gmail if "gmail" in sys.argv else calendar).run()
