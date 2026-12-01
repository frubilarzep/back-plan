# back-plan

Backend en Django + Django REST Framework + PostgreSQL.

## Requisitos

- Python 3.12+
- PostgreSQL (o Docker)

## Puesta en marcha

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # ajusta SECRET_KEY y DATABASE_URL
docker compose up -d db       # opcional: PostgreSQL en Docker (puerto 5433)

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

- API: http://localhost:8000/api/health/
- Admin: http://localhost:8000/admin/
- Swagger UI: http://localhost:8000/api/docs/
- ReDoc: http://localhost:8000/api/redoc/
- Schema OpenAPI: http://localhost:8000/api/schema/

Para regenerar el schema como archivo: `python manage.py spectacular --file schema.yml --validate`

## Tests

```bash
python manage.py test
```
