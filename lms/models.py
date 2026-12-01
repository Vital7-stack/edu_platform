from django.conf import settings
from django.db import models


class Course(models.Model):
    name = models.CharField(max_length=150, verbose_name='Название')
    price = models.PositiveIntegerField(default=100, verbose_name='Цена, руб')
    preview = models.ImageField(upload_to='courses/previews/', verbose_name='Превью', blank=True, null=True)
    description = models.TextField(verbose_name='Описание', blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        verbose_name='Владелец',
        blank=True,
        null=True,
        related_name='courses',
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name='Дата последнего обновления',
    )

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = 'Курс'
        verbose_name_plural = 'Курсы'


class Lesson(models.Model):
    name = models.CharField(max_length=150, verbose_name='Название')
    description = models.TextField(verbose_name='Описание', blank=True)
    video_url = models.URLField(verbose_name='Ссылка на видео', blank=True, null=True)
    preview = models.ImageField(upload_to='lessons/previews/', verbose_name='Превью', blank=True, null=True)
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='lessons',
        verbose_name='Курс',
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        verbose_name='Владелец',
        blank=True,
        null=True,
        related_name='lessons',
    )

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = 'Урок'
        verbose_name_plural = 'Уроки'


class Subscription(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='subscriptions',
        verbose_name='Пользователь',
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='subscriptions',
        verbose_name='Курс',
    )

    def __str__(self):
        return f'{self.user} — {self.course}'

    class Meta:
        verbose_name = 'Подписка'
        verbose_name_plural = 'Подписки'
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'course'],
                name='unique_user_course_subscription',
            )
        ]


class Payment(models.Model):
    """Запись о платеже за курс через Stripe."""

    STATUS_CREATED = 'created'
    STATUS_PAID = 'paid'
    STATUS_FAILED = 'failed'

    STATUS_CHOICES = [
        (STATUS_CREATED, 'Создан'),
        (STATUS_PAID, 'Оплачен'),
        (STATUS_FAILED, 'Ошибка'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='lms_payments',
        verbose_name='Пользователь',
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='lms_payments',
        verbose_name='Курс',
    )

    stripe_product_id = models.CharField(
        max_length=255, blank=True, null=True, verbose_name='ID продукта в Stripe',
    )
    stripe_price_id = models.CharField(
        max_length=255, blank=True, null=True, verbose_name='ID цены в Stripe',
    )
    stripe_session_id = models.CharField(
        max_length=255, blank=True, null=True, verbose_name='ID сессии оплаты в Stripe',
    )

    checkout_url = models.URLField(
        blank=True, null=True, verbose_name='Ссылка на оплату',
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_CREATED,
        verbose_name='Статус',
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Дата создания')

    def __str__(self):
        return f'Платёж {self.pk}: {self.user} — {self.course}'

    class Meta:
        verbose_name = 'Платёж'
        verbose_name_plural = 'Платежи'