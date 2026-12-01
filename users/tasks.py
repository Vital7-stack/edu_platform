from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from users.models import User


@shared_task
def block_inactive_users():
    """Блокирует пользователей, не заходивших более месяца (обновление батчем)."""
    month_ago = timezone.now() - timedelta(days=30)
    users_to_block = User.objects.filter(
        is_active=True,
        last_login__lt=month_ago,
    )
    count = users_to_block.update(is_active=False)  # батч, не по одному
    return f'Заблокировано пользователей: {count}'