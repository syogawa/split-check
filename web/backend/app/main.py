"""FastAPI application entrypoint for SplitBill / FairSplit backend."""

from pathlib import Path
from string import Template

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1 import api_v1_router
from app.schemas import HealthResponse
from app.storage import storage
from scripts.seed_demo import seed_demo_room

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="SplitBill (FairSplit) API",
    version="0.2.0",
    description="Backend API для сервиса совместного разделения чеков и генерации QR-кодов на оплату по ГОСТ Р 56042-2014.",
)

# Разрешаем все origins для удобной интеграции с мобильным клиентом LeCodes
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(api_v1_router)
seed_demo_room(storage)


def _render_template(template_name: str, **context: str) -> str:
    """Рендерит HTML-шаблон из app/templates/ через string.Template."""
    raw_html = (TEMPLATES_DIR / template_name).read_text(encoding="utf-8")
    return Template(raw_html).safe_substitute(**context)


@app.get("/health", response_model=HealthResponse, tags=["System"])
async def root_health_check() -> HealthResponse:
    """Корневой health-check эндпоинт для Docker и мониторинга."""
    return HealthResponse(status="ok", service="FairSplit")


@app.get("/r/{room_id}", response_class=HTMLResponse, tags=["Guest Web"])
async def guest_room_page(room_id: str) -> HTMLResponse:
    """Гостевая веб-страница комнаты разделения чека."""
    room = storage.get_room(room_id)
    if room is None:
        html = _render_template(
            "error.html",
            title="Комната не найдена",
            message=f"Комната с кодом {room_id.strip().upper()} не существует.",
        )
        return HTMLResponse(content=html, status_code=status.HTTP_404_NOT_FOUND)

    return HTMLResponse(content=_render_template("room.html", room_id=room.room_id))


@app.get(
    "/r/{room_id}/pay/{participant_id}",
    response_class=HTMLResponse,
    tags=["Guest Web"],
)
async def guest_payment_page(room_id: str, participant_id: str) -> HTMLResponse:
    """Гостевая страница оплаты с ГОСТ QR-кодом."""
    room = storage.get_room(room_id)
    if room is None:
        html = _render_template(
            "error.html",
            title="Комната не найдена",
            message=f"Комната с кодом {room_id.strip().upper()} не существует.",
        )
        return HTMLResponse(content=html, status_code=status.HTTP_404_NOT_FOUND)

    return HTMLResponse(
        content=_render_template(
            "payment.html",
            room_id=room.room_id,
            participant_id=participant_id,
        )
    )


@app.get("/r/{room_id}/success", response_class=HTMLResponse, tags=["Guest Web"])
async def guest_success_page(room_id: str) -> HTMLResponse:
    """Страница успешного подтверждения оплаты."""
    return HTMLResponse(
        content=_render_template("success.html", room_id=room_id.strip().upper())
    )
