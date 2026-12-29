# edu_platform

Платформа онлайн-обучения на Django + DRF.

## Стек

- Django + DRF, Gunicorn
- PostgreSQL 16
- Redis 7 (брокер Celery)
- Celery (worker + beat)
- Nginx 1.25 (раздача статики и медиа)
- Docker Compose — все сервисы запускаются одной командой

## Запуск локально

1. Склонируйте репозиторий и перейдите в каталог проекта.

2. Создайте файл `.env` на основе шаблона `.env.template` и заполните
   своими значениями (настройки БД, SECRET_KEY, DEBUG и т.д.).

3. Запустите все сервисы одной командой:

   docker compose up -d --build

   Миграции применяются автоматически при старте контейнера app.

4. Создайте суперпользователя (для входа в админку):

   docker compose exec app python manage.py createsuperuser

5. Откройте в браузере:

   - Админка Django: http://localhost:8000/admin/

## Запуск тестов

Тесты запускаются автоматически в GitHub Actions, локально можно так:

   docker compose run --rm app python manage.py test

Линтинг: flake8 (конфигурация — в файле .flake8).

## Настройка CI/CD и деплоя на сервер

Workflow — `.github/workflows/deploy-ci.yml`:

1. На каждый push в ветки develop/main и на pull request'ы:
   - тесты Django на PostgreSQL 16,
   - линтинг flake8,
   - сборка Docker-образа приложения.

2. При push в main после успешных проверок запускается джоба deploy:
   - подключение к серверу по SSH (appleboy/ssh-action),
   - git pull свежего кода,
   - docker compose up -d --build (перезапуск контейнеров).

### Секреты GitHub (Settings → Secrets and variables → Actions)

- SSH_HOST — IP сервера
- SSH_USER — пользователь SSH
- SSH_KEY — приватный SSH-ключ

### Подготовка сервера

- Ubuntu + установленные Docker и Docker Compose
- SSH-доступ по ключу, публичная часть ключа в authorized_keys
- Клон репозитория на сервере (по HTTPS), путь используется в deploy-джобе
- Открытые порты: 22 (SSH), 80 (HTTP)
- Старые службы (gunicorn.service, системный nginx) остановлены
  и отключены, чтобы не занимали порты контейнеров

## Деплой

Деплой выполняется автоматически: любое слияние изменений в main
запускает pipeline, и после успешных проверок приложение обновляется
на сервере без ручных действий.
