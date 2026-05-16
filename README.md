# Ravenol CRM (Flask + SQLite)

Production-ready мини-CRM для СТО: клиенты/авто, каталог масел и фильтров, фиксация замен и “Скоро замена”.

## Запуск локально (Windows)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Откройте `http://127.0.0.1:5000/`.

## Где хранится база

- По умолчанию SQLite создаётся в `instance/ravenol.sqlite3`
- При первом старте таблицы создаются автоматически и каталог масел/фильтров **предзаполняется** (idempotent).

## Переменные окружения

Можно создать файл `.env` в корне проекта:

```env
SECRET_KEY=change-me
DATABASE_PATH=C:\path\to\ravenol.sqlite3
PORT=5000
```

## Деплой на PythonAnywhere (кратко)

1. Создайте web app (Flask) на PythonAnywhere.
2. Залейте проект из GitHub (через “Consoles” → git clone или через “Web” → “Code”).
3. Создайте виртуальное окружение и установите зависимости:

```bash
python3.10 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

4. В разделе **Web**:
   - **WSGI file**: импортируйте приложение из `wsgi.py` (уже готово).
   - Убедитесь, что `working directory` указывает на папку проекта.
5. Нажмите **Reload**. При первом старте база создастся и предзаполнится автоматически.

## Основные страницы

- `/` — Dashboard (поиск + последние клиенты + “Скоро замена”)
- `/clients` — список клиентов
- `/clients/new` — добавить клиента и сразу записать замену
- `/admin/oils` — каталог масел
- `/admin/filters` — каталог фильтров
- `/api/filters?type=oil&engine=2ZR-FE` — JSON (для динамических сценариев)

