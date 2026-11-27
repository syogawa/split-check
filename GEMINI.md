# Правила проекта FairSplit

- Стек: Python 3.12+, FastAPI, Pydantic v2, httpx, qrcode[pil].
- Не менять сигнатуры и поля моделей в `app/schemas.py` без явного запроса.
- Все новые зависимости добавлять в `requirements.txt` с точными версиями.
- Любой написанный код должен покрываться автотестами в папке `tests/` через `pytest` + `fastapi.testclient.TestClient`.
