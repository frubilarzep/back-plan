from django.test import TestCase
from django.urls import reverse


class HealthTests(TestCase):
    def test_health_ok(self):
        response = self.client.get(reverse('health'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'ok')


class ApiDocsTests(TestCase):
    def test_schema_ok(self):
        response = self.client.get(reverse('schema'))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'/api/tasks/', response.content)

    def test_swagger_ui_ok(self):
        response = self.client.get(reverse('swagger-ui'))
        self.assertEqual(response.status_code, 200)

    def test_redoc_ok(self):
        response = self.client.get(reverse('redoc'))
        self.assertEqual(response.status_code, 200)
