"""Rutas del módulo Control de Asistencia: /api/asistencia/<recurso-en-plural>/."""
from rest_framework.routers import DefaultRouter

from asistencia.views import MarcacionViewSet, TurnoViewSet

app_name = "asistencia"

router = DefaultRouter()
router.register("turnos", TurnoViewSet, basename="turno")
router.register("marcaciones", MarcacionViewSet, basename="marcacion")

urlpatterns = router.urls
