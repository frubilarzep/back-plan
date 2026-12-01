from django.db import connection
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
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


@extend_schema(
    responses=inline_serializer(
        name='Me',
        fields={
            'id': serializers.IntegerField(),
            'username': serializers.CharField(),
            'email': serializers.EmailField(),
            'first_name': serializers.CharField(),
            'last_name': serializers.CharField(),
            'is_staff': serializers.BooleanField(),
        },
    ),
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def me(request):
    """Datos básicos del usuario autenticado."""
    user = request.user
    return Response({
        'id': user.id,
        'username': user.username,
        'email': user.email,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'is_staff': user.is_staff,
    })
