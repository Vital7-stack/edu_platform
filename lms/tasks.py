from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

from lms.models import Course, Subscription


@shared_task
def send_course_update_notification(course_id):
    """Отправляет письмо всем подписчикам курса об обновлении материалов."""
    course = Course.objects.get(pk=course_id)
    subscriptions = Subscription.objects.filter(course=course).select_related('user')

    subject = f'Обновление курса: {course.name}'
    message = (
        f'Здравствуйте!\n\n'
        f'Курс «{course.name}» был обновлён — загляните и посмотрите новые материалы.\n\n'
        f'Команда edu_platform'
    )

    sent = 0
    for subscription in subscriptions:
        if subscription.user.email:
            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[subscription.user.email],
                fail_silently=False,
            )
            sent += 1

    return f'Писем отправлено: {sent}'