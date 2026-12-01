from django.http import HttpResponse
from django.shortcuts import get_object_or_404
import stripe
from rest_framework import viewsets, permissions, status, serializers
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.views import APIView
from rest_framework.response import Response
from paginators import LessonPaginator, CoursePaginator

from drf_spectacular.utils import extend_schema, inline_serializer, OpenApiResponse

from lms.models import Course, Lesson, Subscription, Payment
from lms.permissions import IsModerator, IsOwner
from lms.serializers import CourseSerializer, LessonSerializer, PaymentCreateSerializer
from lms.services.stripe_service import create_stripe_product_and_price, create_checkout_session
from datetime import timedelta
from django.utils import timezone
from lms.tasks import send_course_update_notification


@extend_schema(
    summary="CRUD курсов",
    description="Полное управление курсами: создание доступно обычным пользователям, "
                "просмотр и редактирование — владельцу или модератору.",
    tags=["Курсы"],
)
class CourseViewSet(viewsets.ModelViewSet):
    """Полный CRUD для курса одним классом."""

    serializer_class = CourseSerializer
    pagination_class = CoursePaginator

    def get_queryset(self):
        user = self.request.user
        if user.groups.filter(name='moderators').exists():
            return Course.objects.all()
        return Course.objects.filter(owner=user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def perform_update(self, serializer):
        # Проверяем ДО сохранения: updated_at пока старый
        course = self.get_object()
        need_notify = timezone.now() - course.updated_at > timedelta(hours=4)

        serializer.save()  # auto_now обновит updated_at

        # Задача вызывается строго после успешного обновления
        if need_notify:
            send_course_update_notification.delay(course.id)

    def get_permissions(self):
        if self.action in ('create', 'destroy'):
            self.permission_classes = [permissions.IsAuthenticated, ~IsModerator]
        elif self.action in ('list', 'retrieve', 'update', 'partial_update'):
            self.permission_classes = [permissions.IsAuthenticated, IsModerator | IsOwner]
        return super().get_permissions()


@extend_schema(
    summary="Список уроков",
    description="GET возвращает список уроков с пагинацией (параметры page и limit). "
                "POST создаёт новый урок.",
    tags=["Уроки"],
)
class LessonListCreateAPIView(ListCreateAPIView):
    """GET /lessons/ — список уроков, POST /lessons/ — создать урок."""

    serializer_class = LessonSerializer
    pagination_class = LessonPaginator

    def get_queryset(self):
        user = self.request.user
        if user.groups.filter(name='moderators').exists():
            return Lesson.objects.all()
        return Lesson.objects.filter(owner=user)

    def perform_create(self, serializer):
        lesson = serializer.save(owner=self.request.user)
        # Любое изменение урока = обновление курса: фиксируем время
        Course.objects.filter(pk=lesson.course_id).update(updated_at=timezone.now())

    def get_permissions(self):
        if self.request.method == 'POST':
            self.permission_classes = [permissions.IsAuthenticated, ~IsModerator]
        else:  # GET — список
            self.permission_classes = [permissions.IsAuthenticated]
        return super().get_permissions()


@extend_schema(
    summary="Один урок",
    description="Просмотр, редактирование и удаление урока по id. "
                "Редактирование доступно владельцу или модератору.",
    tags=["Уроки"],
)
class LessonRetrieveUpdateDestroyAPIView(RetrieveUpdateDestroyAPIView):
    """GET/PUT/PATCH/DELETE /lessons/<pk>/ — один урок."""

    serializer_class = LessonSerializer

    def perform_update(self, serializer):
        lesson = serializer.save()
        course = lesson.course

        # Проверяем ДО обновления: updated_at курса пока старый
        need_notify = timezone.now() - course.updated_at > timedelta(hours=4)

        # Обновляем updated_at при КАЖДОМ изменении урока,
        # независимо от того, уйдёт уведомление или нет
        Course.objects.filter(pk=course.pk).update(updated_at=timezone.now())

        if need_notify:
            send_course_update_notification.delay(course.id)

    def perform_destroy(self, instance):
        course_id = instance.course_id
        instance.delete()
        # Удаление урока тоже меняет материалы курса
        Course.objects.filter(pk=course_id).update(updated_at=timezone.now())

    def get_queryset(self):
        user = self.request.user
        if user.groups.filter(name='moderators').exists():
            return Lesson.objects.all()
        return Lesson.objects.filter(owner=user)

    def get_permissions(self):
        if self.request.method == 'DELETE':
            self.permission_classes = [permissions.IsAuthenticated, ~IsModerator]
        elif self.request.method in ('PUT', 'PATCH'):
            self.permission_classes = [permissions.IsAuthenticated, IsModerator | IsOwner]
        else:  # GET — просмотр одного урока
            self.permission_classes = [permissions.IsAuthenticated]
        return super().get_permissions()


@extend_schema(
    summary="Переключить подписку на курс",
    description="Создаёт подписку, если её нет, или удаляет, если есть. "
                "Тело запроса не требуется — курс передаётся в URL.",
    request=None,
    responses={
        status.HTTP_200_OK: OpenApiResponse(
            response=inline_serializer(
                name='SubscriptionToggleResponse',
                fields={'message': serializers.CharField()},
            ),
            description="Текст 'подписка добавлена' или 'подписка удалена'",
        ),
        status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Курс не найден"),
    },
    tags=["Подписки"],
)
class SubscriptionToggleAPIView(APIView):
    """POST: добавляет подписку, если её нет, и удаляет, если она есть."""

    def post(self, request, pk):
        course = get_object_or_404(Course, pk=pk)
        subscription, created = Subscription.objects.get_or_create(
            user=request.user, course=course
        )
        if created:
            message = 'подписка добавлена'
        else:
            subscription.delete()
            message = 'подписка удалена'
        return Response({'message': message}, status=status.HTTP_200_OK)


@extend_schema(
    summary="Создать платёж и получить ссылку на оплату",
    description="Создаёт запись о платеже, регистрирует продукт и цену в Stripe, "
                "создаёт сессию оплаты и возвращает ссылку checkout_url. "
                "В теле запроса передаётся id курса: {\"course\": 1}",
    request=PaymentCreateSerializer,
    responses={
        status.HTTP_200_OK: OpenApiResponse(
            response=inline_serializer(
                name='PaymentCreateResponse',
                fields={
                    'payment_id': serializers.IntegerField(),
                    'checkout_url': serializers.URLField(),
                    'stripe_session_id': serializers.CharField(),
                },
            ),
            description="Ссылка на страницу оплаты Stripe",
        ),
        status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Курс не найден"),
        status.HTTP_502_BAD_GATEWAY: OpenApiResponse(description="Ошибка Stripe"),
    },
    tags=["Оплата"],
)
class PaymentCreateAPIView(APIView):
    """POST: создаёт платёж и возвращает ссылку на оплату."""

    def post(self, request):
        serializer = PaymentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        course = serializer.validated_data['course']

        payment = Payment.objects.create(user=request.user, course=course)

        try:
            prod_id, price_id = create_stripe_product_and_price(
                course_title=course.name,
                price_cents=course.price * 100,  # Stripe принимает копейки
            )
            payment.stripe_product_id = prod_id
            payment.stripe_price_id = price_id

            session_id, checkout_url = create_checkout_session(
                payment,
                success_url='http://127.0.0.1:8000/payment/success/',
                cancel_url='http://127.0.0.1:8000/payment/cancel/',
            )
            payment.stripe_session_id = session_id
            payment.checkout_url = checkout_url
            payment.save()

            return Response(
                {
                    'payment_id': payment.id,
                    'checkout_url': checkout_url,
                    'stripe_session_id': session_id,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            payment.status = Payment.STATUS_FAILED
            payment.save()
            return Response(
                {'detail': str(e)},
                status=status.HTTP_502_BAD_GATEWAY,
            )


@extend_schema(
    summary="Статус платежа",
    description="Обращается к Stripe (Session Retrieve) по id сессии, "
                "синхронизирует статус с моделью и возвращает результат.",
    responses={
        status.HTTP_200_OK: OpenApiResponse(
            response=inline_serializer(
                name='PaymentStatusResponse',
                fields={
                    'payment_id': serializers.IntegerField(),
                    'stripe_status': serializers.CharField(),
                    'local_status': serializers.CharField(),
                },
            ),
            description="Статус из Stripe и локальный статус платежа после синхронизации",
        ),
        status.HTTP_400_BAD_REQUEST: OpenApiResponse(
            description="Сессия оплаты ещё не создана (нет stripe_session_id)"
        ),
        status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Платёж не найден"),
        status.HTTP_502_BAD_GATEWAY: OpenApiResponse(
            description="Не удалось получить статус сессии в Stripe"
        ),
    },
    tags=["Оплата"],
)
class PaymentStatusAPIView(APIView):
    """GET: статус платежа из Stripe с синхронизацией с моделью."""

    def get(self, request, pk):
        payment = get_object_or_404(Payment, pk=pk, user=request.user)

        if not payment.stripe_session_id:
            return Response(
                {'detail': 'Сессия оплаты ещё не создана.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            session = stripe.checkout.Session.retrieve(payment.stripe_session_id)
        except Exception:
            return Response(
                {'detail': 'Не удалось получить статус сессии в Stripe.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        # Синхронизация: статус Stripe -> наша модель
        if session.payment_status == 'paid':
            payment.status = Payment.STATUS_PAID
        payment.save()

        return Response({
            'payment_id': payment.id,
            'stripe_status': session.payment_status,
            'local_status': payment.status,
        })


def payment_success(request):
    return HttpResponse("Оплата прошла успешно! 🎉")


def payment_cancel(request):
    return HttpResponse("Оплата отменена. Попробуйте ещё раз.")