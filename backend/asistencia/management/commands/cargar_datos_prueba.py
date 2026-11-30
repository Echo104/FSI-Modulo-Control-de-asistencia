"""Carga datos de prueba para la demostración del Sprint 1 (idempotente).

Crea en la empresa 1: una sede provisional, dos trabajadores provisionales
(core.Trabajador, mientras Personal no publique la tabla real) y tres
dispositivos (WEB-01, MOV-01, QR-01). Los catálogos ya los carga la
migración 0002. Equivalente en SQL: database/02_datos_prueba.sql.

Uso:  python manage.py cargar_datos_prueba [--empresa 1]
"""
from datetime import date

from django.core.management.base import BaseCommand

from asistencia.models import Dispositivo, Estado, TipoDispositivo
from core.models import Establecimiento, Trabajador

ACTOR = "datos_prueba"

TRABAJADORES = [
    ("T0001", "1", "12345678", "QUISPE MAMANI, ANA", date(2024, 1, 2)),
    ("T0002", "1", "87654321", "ROJAS PAZ, LUIS", date(2025, 3, 1)),
]

DISPOSITIVOS = [
    ("WEB-01", TipoDispositivo.WEB, "Portal web de asistencia"),
    ("MOV-01", TipoDispositivo.MOVIL, "Aplicación móvil"),
    ("QR-01", TipoDispositivo.QR, "Lector QR sede principal"),
]


class Command(BaseCommand):
    help = "Carga trabajadores y dispositivos de prueba para la demo del Sprint 1."

    def add_arguments(self, parser):
        parser.add_argument("--empresa", type=int, default=1, help="empresa_id (por defecto 1)")

    def handle(self, *args, **opciones):
        empresa_id = opciones["empresa"]

        sede, _ = Establecimiento.objects.get_or_create(
            codigo_anexo="0000", defaults={"nombre": "Sede principal", "direccion": "Arequipa"}
        )

        for codigo, tipo_doc, numero, nombres, ingreso in TRABAJADORES:
            trabajador, creado = Trabajador.objects.get_or_create(
                empresa_id=empresa_id,
                tipo_documento=tipo_doc,
                numero_documento=numero,
                defaults={
                    "codigo": codigo,
                    "apellidos_nombres": nombres,
                    "fecha_ingreso": ingreso,
                    "establecimiento": sede,
                },
            )
            self._informar("trabajador", f"{trabajador.pk} · {nombres}", creado)

        for codigo, tipo, nombre in DISPOSITIVOS:
            dispositivo, creado = Dispositivo.objects.get_or_create(
                empresa_id=empresa_id,
                codigo=codigo,
                defaults={
                    "establecimiento_id": sede.pk,
                    "tipo_dispositivo_id": tipo,
                    "nombre": nombre,
                    "estado": Estado.ACTIVO,
                    "creado_por": ACTOR,
                },
            )
            self._informar("dispositivo", f"{dispositivo.codigo} ({tipo})", creado)

        self.stdout.write(self.style.SUCCESS("Datos de prueba listos."))

    def _informar(self, entidad: str, detalle: str, creado: bool) -> None:
        estado = "creado" if creado else "ya existía"
        self.stdout.write(f"  {entidad}: {detalle} · {estado}")
