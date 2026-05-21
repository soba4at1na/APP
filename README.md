# Corporate Portal (VK-wall style)

Локальное приложение:
- Backend: FastAPI
- DB: SQLite
- Frontend: HTML/CSS/JS (интерфейс в стиле ленты/стены)

## Быстрый старт через Docker

```powershell
cd C:\Users\Egor\Desktop\Влацкая\Курсовая\APP
docker compose up --build
```

Открыть в браузере: http://127.0.0.1:8010

Данные приложения хранятся в локальной папке `data`, которая подключается в контейнер как volume. Поэтому текущая база `data/portal.db`, загруженные документы и локальные базы угроз сохраняются после перезапуска/пересборки контейнера.

Остановить:

```powershell
docker compose down
```

## Быстрый старт (Windows PowerShell)

```powershell
cd C:\Users\Egor\Desktop\Влацкая\Курсовая\APP
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt
uvicorn app.main:app --reload --port 8010
```

Открыть в браузере: http://127.0.0.1:8010

## Тестовые учётные записи

- `admin` / `admin123`
- `employee` / `employee123`

## Реализовано (расширенный MVP)

- Аутентификация с HttpOnly cookie-сессией
- Защита от перебора пароля (rate-limit)
- Роли `employee` и `admin`
- VK-подобная стена постов
- Лайки и комментарии к постам
- Поиск по стене
- Профиль сотрудника (ФИО, должность, отдел, bio)
- Смена собственного пароля
- Модуль задач (назначение, статусы, приоритеты)
- Модуль документов (каталог ссылок)
- Админ-панель пользователей
- Журнал аудита действий
- Дашборд-статистика
- Управление параметрами безопасности (пароль, сессии, лимиты входа)
- Просмотр/очистка попыток аутентификации
- Просмотр/отзыв активных сессий

## Структура кода

- `app/main.py` — сборка приложения и подключение роутеров
- `app/core/` — БД, безопасность, общие функции
- `app/routers/` — API-эндпоинты по модулям
- `app/schemas.py` — Pydantic-схемы запросов
- `app/static/js/core.js` — базовый клиентский слой (state/helpers/nav)
- `app/static/js/views.js` — загрузка и рендер вкладок
- `app/static/js/events.js` — обработчики UI-событий и bootstrap

## База данных

SQLite файл создается автоматически: `data/portal.db`

## Смоук-тесты API

Перед запуском тестов подними сервер на `127.0.0.1:8010`, затем выполни:

```powershell
.\.venv\Scripts\python.exe -m unittest -v tests\test_smoke_http.py
```

