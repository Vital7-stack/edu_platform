import stripe
from django.conf import settings
from lms.models import Payment

stripe.api_key = settings.STRIPE_SECRET_KEY


def create_stripe_product_and_price(course_title, price_cents):
    """Создаёт продукт и цену в Stripe.

    price_cents: цена в копейках (целое число).
    """
    product = stripe.Product.create(
        name=course_title,
        type='service',
    )

    price = stripe.Price.create(
        product=product.id,
        unit_amount=price_cents,  # Stripe требует цену в наименьших единицах (копейках)
        currency='rub',
    )

    return product.id, price.id


def create_checkout_session(payment_obj, success_url, cancel_url):
    """Создаёт сессию оплаты.

    payment_obj: экземпляр модели Payment (уже сохранены stripe_price_id).
    """
    session = stripe.checkout.Session.create(
        allowed_payment_method_types=['card'],
        line_items=[{
            'price': payment_obj.stripe_price_id,
            'quantity': 1,
        }],
        mode='payment',
        success_url=success_url,
        cancel_url=cancel_url,
        metadata={
            'payment_id': str(payment_obj.id),
            'user_id': str(payment_obj.user.id),
            'course_id': str(payment_obj.course.id),
        },
    )

    return session.id, session.url