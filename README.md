# Бронирование переговорок

Сотрудник выбирает комнату, смотрит свободное время и создаёт бронь. Если за 15 минут её не подтвердить, время снова станет свободным. Администратор добавляет комнаты и указывает, какое в них есть оборудование.

[Задание](https://github.com/StripedMiha/final-project) · [Контракт API](openapi.yaml) · [Почему правила работают именно так](DECISIONS.md)

## Запуск

В корне проекта выполните команду с Docker Compose.

```bash
docker compose up -d --build --wait
```

Откройте [Swagger UI](http://localhost:8000/docs). Для быстрой проверки откройте [страницу health](http://localhost:8000/api/v1/health). В ответе должно быть `{"status":"ok"}`.

Compose запускает API, PostgreSQL 17 и [заглушку календаря](http://localhost:9000/control/mode). При первом запуске база получает случайный пароль. Он хранится в отдельном томе. Файл `.env` для запуска в Docker не нужен. API применяет миграции автоматически.

Остановить сервисы с сохранением данных можно командой `docker compose down`. При ошибке запуска посмотрите `docker compose logs api`.

## Первая бронь через Swagger UI

Учётные записи из задания предназначены только для локального запуска.

| Логин | Пароль | Права |
| --- | --- | --- |
| `alice` | `alice-secret` | Просмотр комнат и работа со своими бронями |
| `bob` | `bob-secret` | Те же права, отдельные брони |
| `admin` | `admin-secret` | Также управляет комнатами и оборудованием |

1. В `POST /auth/token` нажмите **Try it out** и отправьте `{"username":"admin","password":"admin-secret"}`. Скопируйте `access_token` в **Authorize** без слова Bearer. Токен действует 12 часов.
2. Создайте комнату в `POST /resources` с телом `{"name":"Нева","capacity":6}`. Запишите её `id`.
3. Укажите этот номер в `POST /resources/{resource_id}/equipment` и отправьте `{"kind":"projector"}`.
4. Войдите как `alice`, смените токен в **Authorize** и найдите комнату через `GET /resources?equipment=projector`. В `GET /resources/{resource_id}/availability` выберите будущий будний день.
5. В `POST /bookings` передайте UUID в заголовке `Idempotency-Key`. Получить UUID можно командой `python3 -c "import uuid; print(uuid.uuid4())"`. В примере ниже замените номер комнаты и дату на свои.

```json
{
  "resource_id": 1,
  "starts_at": "2030-01-15T10:00:00+03:00",
  "ends_at": "2030-01-15T11:00:00+03:00",
  "comment": "Обсуждение макетов"
}
```

В ответ придёт `201` и бронь со статусом `pending`. Возьмите её `id` и вызовите `POST /bookings/{booking_id}/confirm`. Проверить статус можно через `GET /bookings/{booking_id}`, отменить встречу через `POST /bookings/{booking_id}/cancel`.

### Как проверить повторы и конфликты

Пока комната занята, повторите запрос на создание брони.

| Что изменили в запросе | Что вернёт сервер |
| --- | --- |
| Ничего | `201` и исходный ответ с тем же номером брони |
| Только комментарий | `409 IDEMPOTENCY_MISMATCH`. Ключ уже связан с другими данными |
| Только ключ | `409 SLOT_TAKEN`. Это новая попытка занять то же время |

## Правила бронирования

- Встреча начинается в будущем, в 00, 15, 30 или 45 минут любого часа, и длится от 15 минут до 8 часов. Одна встреча может начаться ровно в момент окончания другой.
- В запросе нужен часовой пояс. Сервис проверяет рабочие дни по Москве (UTC+3) и возвращает время брони в UTC.
- Если календарь недоступен, сервис считает рабочими понедельник–пятницу и возвращает `calendar_data_stale: true`.
- У сотрудника может быть до пяти незавершённых броней в статусе `pending` или `confirmed`. Даже администратор видит только свои брони.
- `GET /bookings` поддерживает фильтры `resource_id`, `status`, `from`, `to` и сортировку по `starts_at` или `created_at`. Например, `GET /bookings?status=confirmed&sort=-starts_at&limit=5` вернёт до пяти подтверждённых встреч, начиная с самой поздней.

## Оборудование

В комнате могут быть проектор (`projector`), доска (`whiteboard`) и видеоконференцсвязь (`video_conference`). Запрос `GET /resources?equipment=projector&equipment=whiteboard&is_active=true` выбирает активные комнаты, где есть **и проектор, и доска**.

Список доступен по `GET /resources/{resource_id}/equipment`. Чтобы посмотреть одну запись, добавьте к пути `/{equipment_id}`.

Администратор добавляет оборудование через POST и снимает через DELETE по адресу записи. Возможны три конфликта с кодом `409`.

| Код | Причина |
| --- | --- |
| `EQUIPMENT_EXISTS` | Такой вид оборудования уже есть в комнате |
| `RESOURCE_INACTIVE` | Комната отключена, добавить оборудование нельзя |
| `EQUIPMENT_IN_USE` | Встреча идёт или запланирована. Снять оборудование можно после окончания или отмены последней брони |

## Тесты

Для тестов на компьютере нужен Python 3.13. HTTP-тесты создают записи и временно переключают календарь в режим сбоя. Используйте локальную базу и заглушку из Compose.

```bash
docker compose up -d --build --wait
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Приёмочные тесты можно запустить отдельно в порядке из задания.

```bash
BASE_URL=http://localhost:8000/api/v1 \
CALENDAR_STUB_URL=http://localhost:9000 \
python -m pytest -v tests/acceptance/test_contract.py tests/acceptance/test_rules.py tests/acceptance/test_hard.py
```

| Команда | Что проверяет |
| --- | --- |
| `python -m pytest -q tests/integration` | Права, одновременные запросы, бронирование и оборудование |
| `python -m pytest -q tests/unit` | Календарь, время и контракт без запуска контейнеров |
| `python -m openapi_spec_validator openapi.yaml` | Формат OpenAPI |
| `ruff check .` и `ruff format --check .` | Код и форматирование |
| `docker compose exec api alembic current` | Применённую миграцию. Ожидается `0002 (head)` |

## Запуск без Docker

1. Установите зависимости в виртуальном окружении, как в разделе «Тесты». Подготовьте пустую базу PostgreSQL с правом установки `btree_gist`.
2. Скопируйте `.env.example` в `.env`, раскомментируйте и заполните `DATABASE_URL`. Выполните `alembic upgrade head`.
3. В отдельных терминалах с активированным окружением запустите `uvicorn stub_calendar.main:app --port 9000` и `uvicorn app.main:app --port 8000`.

Адрес календаря задаёт `CALENDAR_BASE_URL`. По умолчанию это `http://127.0.0.1:9000` при локальном запуске и `http://calendar:9000` в Docker. Вне тестов можно указать `https://isdayoff.ru`. Интервал фоновой проверки `CLEANUP_INTERVAL` по умолчанию равен 5 секундам.
