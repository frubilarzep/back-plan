from django.db import connection
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@extend_schema(
    responses=inline_serializer(
        name='Health',
        fields={
            'status': serializers.CharField(),
            'database': serializers.CharField(),
        },
    ),
)
@api_view(['GET'])
@permission_classes([AllowAny])
def health(request):
    """Verifica que la API y la base de datos respondan."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')
    return Response({'status': 'ok', 'database': connection.vendor})
