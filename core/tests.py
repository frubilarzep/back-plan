from django.test import TestCase
from django.urls import reverse


class HealthTests(TestCase):
    def test_health_ok(self):
        response = self.client.get(reverse('health'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'ok')


class AuthTests(TestCase):
    """Contrato que usa el front: POST /api/auth/token/ → {access, refresh}."""

    def setUp(self):
        from django.contrib.auth import get_user_model

        self.password = 'una-clave-segura-123'
        self.user = get_user_model().objects.create_user(username='ana', password=self.password)

    def login(self, username='ana', password=None):
        return self.client.post(
            reverse('token_obtain_pair'),
            {'username': username, 'password': password or self.password},
            content_type='application/json',
        )

    def test_login_ok_devuelve_access_y_refresh(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.json())
        self.assertIn('refresh', response.json())

    def test_login_credenciales_invalidas_401(self):
        response = self.login(password='incorrecta')
        self.assertEqual(response.status_code, 401)

    def test_login_usuario_inactivo_401(self):
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.login().status_code, 401)

    def test_me_requiere_token(self):
        self.assertEqual(self.client.get(reverse('me')).status_code, 401)

    def test_me_con_bearer(self):
        access = self.login().json()['access']
        response = self.client.get(reverse('me'), HTTP_AUTHORIZATION=f'Bearer {access}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['username'], 'ana')

    def test_token_invalido_401(self):
        response = self.client.get(reverse('me'), HTTP_AUTHORIZATION='Bearer no-es-un-jwt')
        self.assertEqual(response.status_code, 401)

    def test_refresh_devuelve_nuevo_access(self):
        refresh = self.login().json()['refresh']
        response = self.client.post(
            reverse('token_refresh'), {'refresh': refresh}, content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.json())

    def test_tasks_con_bearer(self):
        """Flujo del front: login y luego GET /api/tasks/ con el token."""
        access = self.login().json()['access']
        auth = {'HTTP_AUTHORIZATION': f'Bearer {access}'}
        self.assertEqual(self.client.get('/api/tasks/').status_code, 401)
        self.assertEqual(self.client.get('/api/tasks/', **auth).status_code, 200)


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
