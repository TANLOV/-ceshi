import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, HttpUrl
from playwright.sync_api import sync_playwright

DB_PATH = Path(os.getenv("USAGE_DB_PATH", "usage.db"))
ALLOWED_API_KEYS = {
    key.strip() for key in os.getenv("API_KEYS", "demo-key").split(",") if key.strip()
}

app = FastAPI(
    title="Screenshot API",
    description="Capture website screenshots through API keys and usage tracking.",
    version="1.0.0",
)


class ScreenshotRequest(BaseModel):
    url: HttpUrl
    full_page: bool = True
    viewport_width: int = 1280
    viewport_height: int = 720
    wait_until: str = "networkidle"


class ScreenshotResponse(BaseModel):
    image_base64: str
    content_type: str = "image/png"
    created_at: str


@contextmanager
def get_db_conn():
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_db_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS usage_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                api_key TEXT NOT NULL,
                target_url TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


@app.on_event("startup")
def on_startup():
    init_db()


def require_api_key(x_api_key: Optional[str] = Header(default=None)) -> str:
    if not x_api_key or x_api_key not in ALLOWED_API_KEYS:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return x_api_key


def log_usage(api_key: str, target_url: str):
    with get_db_conn() as conn:
        conn.execute(
            "INSERT INTO usage_logs(api_key, target_url, created_at) VALUES (?, ?, ?)",
            (api_key, target_url, datetime.now(timezone.utc).isoformat()),
        )


def render_screenshot(payload: ScreenshotRequest) -> bytes:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            viewport={"width": payload.viewport_width, "height": payload.viewport_height}
        )
        page.goto(str(payload.url), wait_until=payload.wait_until, timeout=45000)
        png_bytes = page.screenshot(full_page=payload.full_page, type="png")
        browser.close()
        return png_bytes


@app.post("/v1/screenshot", response_model=ScreenshotResponse)
def capture_screenshot(
    payload: ScreenshotRequest, api_key: str = Depends(require_api_key)
):
    try:
        png_bytes = render_screenshot(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Screenshot failed: {exc}") from exc

    log_usage(api_key, str(payload.url))

    import base64

    return ScreenshotResponse(
        image_base64=base64.b64encode(png_bytes).decode("utf-8"),
        created_at=datetime.now(timezone.utc).isoformat(),
    )


@app.get("/v1/usage/{api_key}")
def get_usage(api_key: str, admin_token: Optional[str] = Header(default=None)):
    expected = os.getenv("ADMIN_TOKEN", "admin-demo-token")
    if admin_token != expected:
        raise HTTPException(status_code=401, detail="Invalid admin token")

    with get_db_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM usage_logs WHERE api_key = ?", (api_key,)
        ).fetchone()

    total_requests = int(row[0]) if row else 0
    return {"api_key": api_key, "total_requests": total_requests, "price_hint": f"${total_requests * 0.01:.2f}"}
