"""FastAPI application entrypoint for SplitBill / FairSplit backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path
from string import Template

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from scripts.seed_demo import seed_demo_room

from app.api.v1 import api_v1_router
from app.schemas import HealthResponse
from app.services.payment import build_payment_data
from app.storage import storage

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Создаёт DEMO-комнату в текущем хранилище при старте приложения."""
    seed_demo_room(storage)
    yield


app = FastAPI(
    title="SplitBill (FairSplit) API",
    version="0.2.0",
    description="Backend API для сервиса совместного разделения чеков и генерации QR-кодов на оплату по ГОСТ Р 56042-2014.",
    lifespan=lifespan,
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
    """Страница оплаты: сумма, ГОСТ-QR и ссылка на перевод без подтверждения оплаты."""
    room = storage.get_room(room_id)
    if room is None:
        html = _render_template(
            "error.html",
            title="Комната не найдена",
            message=f"Комната с кодом {room_id.strip().upper()} не существует.",
        )
        return HTMLResponse(content=html, status_code=status.HTTP_404_NOT_FOUND)

    participant = next((p for p in room.participants if p.id == participant_id), None)
    amount = participant.total_owed if participant is not None else 0.0
    participant_name = (
        participant.name if participant is not None else "Участник не найден"
    )

    if participant is not None and amount > 0:
        payment = build_payment_data(room, participant)
        payment_block = (
            '<div class="qr-frame">'
            '<img class="qr-image" '
            f'src="data:image/png;base64,{payment.qr_code_base64}" '
            'alt="Платёжный QR-код по ГОСТ Р 56042-2014" />'
            "</div>"
            '<p class="muted small">Отсканируйте QR-код в приложении банка</p>'
        )
    else:
        payment_block = (
            '<p class="muted" id="pay-message">'
            "Сумма долга равна 0 ₽ — перевод не требуется. "
            "Выберите позиции чека, чтобы появилась сумма к оплате."
            "</p>"
        )

    transfer_link = ""
    if participant is not None and amount > 0 and room.payment_url:
        safe_url = escape(room.payment_url, quote=True)
        transfer_link = (
            '<a id="transfer-link" class="btn btn-primary btn-block" '
            f'href="{safe_url}" target="_blank" rel="noopener noreferrer">'
            "Открыть ссылку на перевод</a>"
        )

    return HTMLResponse(
        content=_render_template(
            "payment.html",
            room_id=escape(room.room_id, quote=True),
            participant_id=escape(participant_id, quote=True),
            participant_name=escape(participant_name),
            amount=f"{amount:.2f} ₽",
            payment_block=payment_block,
            transfer_link=transfer_link,
        )
    )


@app.get("/r/{room_id}/success", response_class=HTMLResponse, tags=["Guest Web"])
async def guest_success_page(room_id: str) -> HTMLResponse:
    """Нейтральный экран с напоминанием проверить перевод в банке, без статуса оплаты."""
    return HTMLResponse(
        content=_render_template("success.html", room_id=room_id.strip().upper())
    )
