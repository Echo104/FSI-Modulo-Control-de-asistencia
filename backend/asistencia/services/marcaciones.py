"""Reglas de negocio de HU-02 · Registro de marcaciones (capa de servicios).

La marcación es un evento crudo e inmutable: solo se inserta, dentro de una
transacción, con la fecha y hora fijadas por el servidor (UTC).
"""
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers

from asistencia.models import Dispositivo, Estado, Marcacion, SiNo, TipoDispositivo, TipoMarcacion
from core.models import Trabajador

VENTANA_POR_DEFECTO_SEG = 120


def ventana_antiduplicado_seg() -> int:
    """CA-04: ventana anti-duplicado en segundos (parámetro configurable)."""
    return int(getattr(settings, "ASISTENCIA_VENTANA_ANTIDUPLICADO_SEG", VENTANA_POR_DEFECTO_SEG))


def hoy_local() -> date:
    """Fecha civil actual en la zona horaria del módulo (America/Lima)."""
    return timezone.now().astimezone(ZoneInfo(settings.TIME_ZONE)).date()


# ----------------------------------------------------------------------
# Resolución de referencias: devuelven la instancia o lanzan ValidationError
# con el mensaje; el serializer lo asocia al campo correspondiente.
# ----------------------------------------------------------------------
def resolver_trabajador(trabajador_id: int, fecha: date | None = None) -> Trabajador:
    """CA-12 (provisional): el trabajador existe, está activo y la fecha cae en su vínculo.

    Mientras Personal no publique core.trabajador se valida contra la tabla
    provisional `core.Trabajador` del repositorio.
    """
    trabajador = Trabajador.objects.filter(pk=trabajador_id).first()
    if trabajador is None:
        raise serializers.ValidationError(f"El trabajador {trabajador_id} no existe.")
    if not trabajador.activo:
        raise serializers.ValidationError(f"El trabajador {trabajador_id} está inactivo.")
    fecha = fecha or hoy_local()
    if fecha < trabajador.fecha_ingreso:
        raise serializers.ValidationError(
            f"El trabajador aún no está vigente: su fecha de ingreso es {trabajador.fecha_ingreso:%Y-%m-%d}."
        )
    if trabajador.fecha_cese is not None and fecha > trabajador.fecha_cese:
        raise serializers.ValidationError(
            f"El trabajador cesó el {trabajador.fecha_cese:%Y-%m-%d}; no puede registrar marcaciones."
        )
    return trabajador


def resolver_tipo_marcacion(codigo: str) -> TipoMarcacion:
    """CA-05: tipo distinto de ENT/SAL/IRF/FRF o inactivo responde 400."""
    tipo = TipoMarcacion.objects.filter(pk=codigo).first()
    if tipo is None:
        validos = ", ".join(TipoMarcacion.objects.filter(estado=Estado.ACTIVO).values_list("pk", flat=True))
        raise serializers.ValidationError(
            f"Tipo de marcación «{codigo}» no válido. Use uno de: {validos}."
        )
    if not tipo.activo:
        raise serializers.ValidationError(f"El tipo de marcación «{codigo}» está inactivo.")
    return tipo


def resolver_dispositivo(empresa_id: int, codigo: str) -> Dispositivo:
    """CA-06: dispositivo inexistente o inactivo (o de un método inactivo) responde 400."""
    dispositivo = (
        Dispositivo.objects.select_related("tipo_dispositivo")
        .filter(empresa_id=empresa_id, codigo=codigo)
        .first()
    )
    if dispositivo is None:
        raise serializers.ValidationError(
            f"No existe un dispositivo con código «{codigo}» en la empresa {empresa_id}."
        )
    if not dispositivo.activo:
        raise serializers.ValidationError(
            f"El dispositivo «{codigo}» está inactivo y no acepta marcaciones."
        )
    if not dispositivo.tipo_dispositivo.activo:
        raise serializers.ValidationError(
            f"El método de marcación {dispositivo.tipo_dispositivo_id} no está habilitado en esta versión."
        )
    return dispositivo


# ----------------------------------------------------------------------
# Inserción
# ----------------------------------------------------------------------
def _verificar_ventana(trabajador_id: int, tipo: TipoMarcacion, ahora) -> None:
    """CA-04: dos marcaciones del mismo tipo dentro de la ventana cuentan como una."""
    ventana = ventana_antiduplicado_seg()
    if ventana <= 0:
        return
    reciente = (
        Marcacion.objects.filter(
            trabajador_id=trabajador_id,
            tipo_marcacion=tipo,
            fecha_hora__gt=ahora - timedelta(seconds=ventana),
            fecha_hora__lte=ahora,
        )
        .order_by("-fecha_hora")
        .first()
    )
    if reciente is not None:
        segundos = int((ahora - reciente.fecha_hora).total_seconds())
        raise serializers.ValidationError(
            {"non_field_errors": [
                f"Ya se registró una marcación {tipo.codigo} de este trabajador hace {segundos} s "
                f"(ventana anti-duplicado de {ventana} s): se considera el mismo evento."
            ]}
        )


@transaction.atomic
def registrar_marcacion(
    *,
    trabajador: Trabajador,
    tipo_marcacion: TipoMarcacion,
    dispositivo: Dispositivo,
    actor: str,
    observacion: str | None = None,
    latitud=None,
    longitud=None,
    ip_origen: str | None = None,
) -> Marcacion:
    """CA-01/CA-02: inserta la marcación con la hora del servidor (UTC) y `creado_por`.

    - CA-08: las coordenadas solo se guardan si el método las requiere (MOV).
    - CA-10: la IP de origen solo se guarda para el método WEB.
    - CA-03: el duplicado exacto que escape a la ventana lo rechaza la BD (UNIQUE).
    """
    ahora = timezone.now()
    _verificar_ventana(trabajador.pk, tipo_marcacion, ahora)

    es_web = dispositivo.tipo_dispositivo_id == TipoDispositivo.WEB
    guarda_coordenadas = dispositivo.requiere_ubicacion

    try:
        with transaction.atomic():
            return Marcacion.objects.create(
                empresa_id=trabajador.empresa_id,
                trabajador_id=trabajador.pk,
                fecha_hora=ahora,
                tipo_marcacion=tipo_marcacion,
                dispositivo=dispositivo,
                es_manual=SiNo.NO,
                observacion=observacion or None,
                latitud=latitud if guarda_coordenadas else None,
                longitud=longitud if guarda_coordenadas else None,
                ip_origen=ip_origen if es_web else None,
                creado_por=actor,
            )
    except IntegrityError:
        raise serializers.ValidationError(
            {"non_field_errors": [
                f"Ya existe una marcación {tipo_marcacion.codigo} del trabajador {trabajador.pk} "
                f"en el mismo instante ({ahora.isoformat()})."
            ]}
        )
