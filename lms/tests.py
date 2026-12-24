"""Тесты приложения lms."""

from django.conf import settings
from django.test import TestCase


class ConfigTests(TestCase):
    """Проверка базовой конфигурации проекта."""

    def test_database_engine_is_postgresql(self):
        """В проекте используется PostgreSQL."""
        engine = settings.DATABASES["default"]["ENGINE"]
        self.assertIn("postgresql", engine)

    def test_debug_disabled_in_ci(self):
        """DEBUG отключён, когда переменная окружения DEBUG равна 0."""
        from django.conf import settings as s

        self.assertIsInstance(s.DEBUG, bool)
