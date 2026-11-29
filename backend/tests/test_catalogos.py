"""Pruebas de los catálogos y del dispositivo (issue #15 · HU-02)."""
import pytest
from django.db import IntegrityError, transaction

from asistencia.models import (
    Dispositivo,
    EstadoAsistencia,
    TipoDispositivo,
    TipoMarcacion,
    TipoPermiso,
)
from tests.conftest import crear_dispositivo

pytestmark = pytest.mark.django_db


def test_seed_tipo_marcacion_carga_los_cuatro_tipos_activos():
    assert set(TipoMarcacion.objects.filter(estado="A").values_list("pk", flat=True)) == {
        "ENT", "SAL", "IRF", "FRF"
    }


def test_seed_tipo_dispositivo_con_bio_inactivo_y_mov_con_ubicacion():
    codigos = dict(TipoDispositivo.objects.values_list("pk", "estado"))
    assert codigos == {"WEB": "A", "MOV": "A", "QRC": "A", "MAN": "A", "BIO": "I"}
    ubicacion = dict(TipoDispositivo.objects.values_list("pk", "requiere_ubicacion"))
    assert ubicacion["MOV"] == "S"
    assert all(v == "N" for k, v in ubicacion.items() if k != "MOV")


def test_seed_estado_asistencia_y_tipo_permiso():
    estados = {e.pk: e for e in EstadoAsistencia.objects.all()}
    assert set(estados) == {"PRE", "TAR", "FAL", "FJU", "PER", "VAC", "DME", "FER", "DES"}
    assert {k for k, e in estados.items() if e.cuenta_trabajado == "S"} == {"PRE", "TAR"}
    assert {k for k, e in estados.items() if e.cuenta_falta == "S"} == {"FAL"}

    permisos = {p.pk: p for p in TipoPermiso.objects.select_related("estado_resultante")}
    assert set(permisos) == {"PCG", "PSG", "VAC", "DME", "JUS", "LIC"}
    assert permisos["JUS"].estado_resultante_id == "FJU"
    assert permisos["DME"].requiere_sustento == "S"
    assert all(p.estado_resultante_id in {"PER", "VAC", "DME", "FJU"} for p in permisos.values())


def test_seed_registra_auditoria_de_creacion():
    tipo = TipoMarcacion.objects.get(pk="ENT")
    assert tipo.creado_por == "seed"
    assert tipo.creado_en is not None


def test_dispositivo_codigo_unico_por_empresa():
    crear_dispositivo("WEB-01", "WEB")
    crear_dispositivo("WEB-01", "WEB", empresa_id=2)  # misma clave en otra empresa: permitido
    with pytest.raises(IntegrityError), transaction.atomic():
        crear_dispositivo("WEB-01", "WEB")
    assert Dispositivo.objects.filter(codigo="WEB-01").count() == 2
