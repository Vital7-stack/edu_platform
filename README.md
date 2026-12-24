# edu_platform

Платформа онлайн-обучения на Django + DRF.

## Запуск проекта

1. Создайте файл `.env` на основе шаблона `.env.sample` и заполните его своими значениями.

2. Запустите все сервисы:

   docker compose up -d --build

   Миграции применятся автоматически при старте контейнера app.

3. Создайте суперпользователя (если нужно входить в админку):

   docker compose exec app python manage.py createsuperuser

4. Соберите статику:

   docker compose exec app python manage.py collectstatic

## Где что смотреть

- Админка Django: http://localhost:8000/admin/

## Деплой на сервер

Проект развёрнут на удалённом сервере (Ubuntu, Yandex Cloud): gunicorn + nginx,
доступен по http://51.250.10.152. Секреты — в GitHub Secrets и переменных
окружения (шаблон — `.env.template`). CI/CD: GitHub Actions — при push в `main`
прогоняются тесты (PostgreSQL) и flake8, затем автоматический деплой по SSH.


Проверка деплоя: свежий push в main запускает тесты и автодеплой.
