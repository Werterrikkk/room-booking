# Бронирование переговорок

Сотрудник выбирает комнату по вместимости и оборудованию, смотрит свободное время и создаёт бронь. На подтверждение есть 15 минут. Администратор создаёт комнаты и управляет их оснащением.

Сервис реализует [задание](https://github.com/StripedMiha/final-project). Контракт описан в [openapi.yaml](openapi.yaml), принятые решения и ограничения собраны в [DECISIONS.md](DECISIONS.md).

## Запуск

В корне проекта выполните команду с Docker Compose v2 или новее.

```bash
docker compose up -d --build --wait
```

Compose поднимает PostgreSQL 17, заглушку календаря и API. При первом запуске контейнер базы генерирует случайный пароль в отдельном томе. Файл `.env` для этого сценария не требуется. Перед запуском Uvicorn команда `alembic upgrade head` создаёт схему и три демонстрационные учётные записи.

| Что открыть | Адрес |
| --- | --- |
| Интерактивная документация | [localhost:8000/docs](http://localhost:8000/docs) |
| Проверка API | [localhost:8000/api/v1/health](http://localhost:8000/api/v1/health) |
| Режим тестового календаря | [localhost:9000/control/mode](http://localhost:9000/control/mode) |

Порты API и заглушки доступны только с локального компьютера. Порт базы наружу не проброшен. Команда `docker compose down` остановит сервисы и сохранит данные. Для просмотра ошибок используйте `docker compose logs api`.

## Первая бронь через Swagger UI

| Логин | Учебный пароль | Права |
| --- | --- | --- |
| `admin` | `admin-secret` | Создание комнат, управление оборудованием и собственными бронями |
| `alice` | `alice-secret` | Просмотр комнат и работа со своими бронями |
| `bob` | `bob-secret` | Те же права, отдельные брони |

Эти данные опубликованы в задании. Стенд с демонстрационными пользователями предназначен только для локального запуска.

1. В [Swagger UI](http://localhost:8000/docs) откройте `POST /auth/token`, нажмите **Try it out**, отправьте `{"username":"admin","password":"admin-secret"}`. Скопируйте значение `access_token` и вставьте в **Authorize** без слова Bearer. Токен действует 12 часов.
2. Создайте комнату через `POST /resources` с телом `{"name":"Нева","capacity":6}`. Запишите полученный `id`.
3. В `POST /resources/{resource_id}/equipment` укажите этот номер и отправьте `{"kind":"projector"}`.
4. Получите токен Alice и смените его через **Authorize**. Запросите `GET /resources?equipment=projector`. Для выбранной комнаты посмотрите `GET /resources/{resource_id}/availability` на будущий будний день.
5. В `POST /bookings` передайте новый UUID в заголовке `Idempotency-Key`. Для тела возьмите пример ниже, заменив номер комнаты и дату на выбранные.
6. В ответе `201` найдите номер брони и вызовите `POST /bookings/{booking_id}/confirm`. Проверить текущий статус можно через `GET /bookings/{booking_id}`. Для освобождения времени вызовите `POST /bookings/{booking_id}/cancel`.

```json
{
  "resource_id": 1,
  "starts_at": "2030-01-15T10:00:00+03:00",
  "ends_at": "2030-01-15T11:00:00+03:00",
  "comment": "Обсуждение макетов"
}
```

UUID можно получить командой `python3 -c "import uuid; print(uuid.uuid4())"`. Повтор одного запроса с прежним ключом вернёт исходный ответ. Если изменить тело, сохранив ключ, сервис вернёт `409 IDEMPOTENCY_MISMATCH`.

## Правила

- Начало встречи должно быть в будущем и попадать на четверть часа. Встреча длится от 15 минут до 8 часов. Соседние интервалы могут иметь общую границу.
- Сутки определяются по московскому времени (UTC+3). В запросе нужно передать часовой пояс. Время брони в ответе приводится к UTC.
- На одного сотрудника допускается пять незавершённых броней в статусе `pending` или `confirmed`. Отменённые брони сохраняются в истории.
- Когда календарь недоступен, сервис считает рабочими понедельник–пятницу и возвращает `calendar_data_stale: true`.
- `GET /bookings` показывает только свои брони. Доступны фильтры `resource_id`, `status`, `from`, `to` и сортировка по `starts_at` или `created_at`. Знак минус перед полем задаёт убывание. Например, `GET /bookings?status=confirmed&sort=-starts_at&limit=5`.

## Расширение «Оборудование»

Поддерживаются проектор (`projector`), доска (`whiteboard`) и видеоконференцсвязь (`video_conference`). В комнате можно отметить каждый вид один раз. Фильтр `GET /resources?equipment=projector&equipment=whiteboard&is_active=true` выбирает действующие комнаты, где есть **оба** вида оборудования.

| Операция | Доступ | Результат |
| --- | --- | --- |
| `GET /resources/{resource_id}/equipment` | Любой сотрудник | Список оснащения комнаты |
| `GET /resources/{resource_id}/equipment/{equipment_id}` | Любой сотрудник | Одна запись |
| `POST /resources/{resource_id}/equipment` | Администратор | `201` и заголовок `Location` |
| `DELETE /resources/{resource_id}/equipment/{equipment_id}` | Администратор | `204` без тела |

Повторное добавление даёт `409 EQUIPMENT_EXISTS`, добавление в неактивную комнату даёт `409 RESOURCE_INACTIVE`. Пока есть текущая или будущая активная бронь, удаление блокируется с `409 EQUIPMENT_IN_USE`. После отмены последней такой брони оборудование можно снять.

## Проверка

Для запуска тестов на хосте нужен Python 3.13. HTTP-тесты создают комнаты и брони, а также временно меняют режим заглушки. Используйте отдельную локальную базу и запускайте тесты последовательно. Оставьте стандартный адрес календаря.

```bash
docker compose up -d --build --wait
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Для отдельного запуска приёмки в порядке из задания выполните следующую команду.

```bash
BASE_URL=http://localhost:8000/api/v1 \
CALENDAR_STUB_URL=http://localhost:9000 \
python -m pytest -v tests/acceptance/test_contract.py tests/acceptance/test_rules.py tests/acceptance/test_hard.py
```

- `python -m pytest -q tests/integration` проверяет API, конкуренцию, права и оборудование.
- `python -m pytest -q tests/unit` работает без запущенных контейнеров. Ответы календаря имитирует `httpx.MockTransport`.
- `python -m openapi_spec_validator openapi.yaml` проверяет контракт.
- `ruff check .` и `ruff format --check .` проверяют код.
- `docker compose exec api alembic current` показывает текущую миграцию. Ожидается `0002 (head)`.

## Запуск без Docker

Установите зависимости в виртуальном окружении, как показано выше. Понадобится пустая PostgreSQL с правом установки расширения `btree_gist`. Скопируйте `.env.example` в `.env`, раскомментируйте и заполните `DATABASE_URL` для своей базы. Выполните `alembic upgrade head`. В двух терминалах с активированным окружением запустите `uvicorn stub_calendar.main:app --port 9000` и `uvicorn app.main:app --port 8000`.

`CALENDAR_BASE_URL` задаёт адрес календаря. Без Docker по умолчанию используется `http://127.0.0.1:9000`, в Compose используется `http://calendar:9000`. Для работы с реальным календарём вне тестов можно указать `https://isdayoff.ru`. Интервал фоновой проверки задаёт `CLEANUP_INTERVAL` в секундах, по умолчанию 5.

## Где искать код

| Путь | Назначение |
| --- | --- |
| [app/main.py](app/main.py) | Подключение маршрутов, запуск и остановка клиента календаря и фоновой задачи |
| [app/routers](app/routers) | HTTP-параметры, модели ответов, коды успешных операций |
| [app/services](app/services) | Права доступа, сценарии, транзакции |
| [app/repositories](app/repositories) | Запросы SQLAlchemy |
| [app/policy.py](app/policy.py) | Срок подтверждения, лимит и проверки времени |
| [app/handlers.py](app/handlers.py) | Единый формат ошибок |
| [migrations/versions](migrations/versions) | Схема ядра, ограничение пересечений и отдельная миграция оборудования |
