"""Modelos del esquema `asistencia` (ver Diccionario de Datos del módulo).

Todas las tablas llevan `empresa_id` (diseño multiempresa) y los campos de
auditoría `creado_en`, `creado_por`, `actualizado_en` y `actualizado_por`.
No hay borrado físico en catálogos ni configuración: se usa `estado = I`.
"""
from django.db import models
from django.db.models import F, Q


class Estado(models.TextChoices):
    """Estado de habilitación del registro (baja lógica)."""

    ACTIVO = "A", "Activo"
    INACTIVO = "I", "Inactivo"


class SiNo(models.TextChoices):
    SI = "S", "Sí"
    NO = "N", "No"


class AuditoriaModel(models.Model):
    """Campos de auditoría comunes a toda tabla del módulo.

    `actualizado_en` y `actualizado_por` quedan nulos hasta la primera
    modificación (los completa la capa de servicios, no el ORM).
    """

    creado_en = models.DateTimeField(auto_now_add=True)
    creado_por = models.CharField(max_length=128)
    actualizado_en = models.DateTimeField(null=True, blank=True)
    actualizado_por = models.CharField(max_length=128, null=True, blank=True)

    class Meta:
        abstract = True


class Turno(AuditoriaModel):
    """E5M_TURNO · Horario base de trabajo (tabla asistencia.turno)."""

    TOLERANCIA_MIN = 0
    TOLERANCIA_MAX = 120
    REFRIGERIO_MIN = 0
    REFRIGERIO_MAX = 180

    id = models.AutoField(primary_key=True, db_column="turno_id")
    empresa_id = models.BigIntegerField()
    nombre = models.CharField(max_length=100)
    hora_entrada = models.TimeField()
    hora_salida = models.TimeField()
    tolerancia_min = models.PositiveSmallIntegerField(default=10)
    refrigerio_min = models.PositiveSmallIntegerField(default=0)
    cruza_medianoche = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.NO
    )
    estado = models.CharField(
        max_length=1, choices=Estado.choices, default=Estado.ACTIVO
    )

    class Meta:
        db_table = 'asistencia"."turno'
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa_id", "nombre"], name="uq_turno_empresa_nombre"
            ),
            models.CheckConstraint(
                condition=Q(tolerancia_min__gte=0) & Q(tolerancia_min__lte=120),
                name="ck_turno_tolerancia_0_120",
            ),
            models.CheckConstraint(
                condition=Q(refrigerio_min__gte=0) & Q(refrigerio_min__lte=180),
                name="ck_turno_refrigerio_0_180",
            ),
            models.CheckConstraint(
                condition=Q(cruza_medianoche__in=["S", "N"]),
                name="ck_turno_cruza_medianoche_sn",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]),
                name="ck_turno_estado_ai",
            ),
            # Si no cruza la medianoche, la salida debe ser posterior a la entrada.
            models.CheckConstraint(
                condition=Q(cruza_medianoche="S")
                | Q(hora_salida__gt=F("hora_entrada")),
                name="ck_turno_salida_mayor_entrada_o_cruza",
            ),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.hora_entrada:%H:%M}-{self.hora_salida:%H:%M})"

    @property
    def activo(self) -> bool:
        return self.estado == Estado.ACTIVO

    def dias_activos(self):
        """Días del turno vigentes (estado A) ordenados de lunes (1) a domingo (7)."""
        return self.dias.filter(estado=Estado.ACTIVO).order_by("dia_semana")


class TurnoDia(AuditoriaModel):
    """E5M_TURNO_DIA · Días de la semana de cada turno (tabla asistencia.turno_dia).

    `dia_semana`: 1 = lunes … 7 = domingo (ISO 8601). Un día aparece una sola
    vez por turno. Un día no laborable (N) genera estado DES en la consolidación.
    """

    DIA_MIN = 1
    DIA_MAX = 7

    id = models.AutoField(primary_key=True, db_column="turno_dia_id")
    turno = models.ForeignKey(
        Turno, on_delete=models.PROTECT, related_name="dias", db_column="turno_id"
    )
    dia_semana = models.PositiveSmallIntegerField()
    laborable = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.SI
    )
    estado = models.CharField(
        max_length=1, choices=Estado.choices, default=Estado.ACTIVO
    )

    class Meta:
        db_table = 'asistencia"."turno_dia'
        ordering = ["turno_id", "dia_semana"]
        constraints = [
            models.UniqueConstraint(
                fields=["turno", "dia_semana"], name="uq_turno_dia_turno_dia"
            ),
            models.CheckConstraint(
                condition=Q(dia_semana__gte=1) & Q(dia_semana__lte=7),
                name="ck_turno_dia_dia_semana_1_7",
            ),
            models.CheckConstraint(
                condition=Q(laborable__in=["S", "N"]),
                name="ck_turno_dia_laborable_sn",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]),
                name="ck_turno_dia_estado_ai",
            ),
        ]

    def __str__(self):
        return f"{self.turno_id} · día {self.dia_semana} ({self.laborable})"


# ----------------------------------------------------------------------
# Catálogos (E5Z_*) · carga inicial por seed en la migración 0002.
# PK = código legible de 3 letras; nunca se borran, se inactivan.
# ----------------------------------------------------------------------
class CatalogoModel(AuditoriaModel):
    """Base de los catálogos referenciales del módulo."""

    codigo = models.CharField(max_length=3, primary_key=True)
    descripcion = models.CharField(max_length=100)
    estado = models.CharField(
        max_length=1, choices=Estado.choices, default=Estado.ACTIVO
    )

    class Meta:
        abstract = True
        ordering = ["codigo"]

    def __str__(self):
        return f"{self.codigo} · {self.descripcion}"

    @property
    def activo(self) -> bool:
        return self.estado == Estado.ACTIVO


class TipoMarcacion(CatalogoModel):
    """E5Z_TIPO_MARCACION · ENT, SAL, IRF, FRF (tabla asistencia.tipo_marcacion)."""

    ENTRADA = "ENT"
    SALIDA = "SAL"
    INICIO_REFRIGERIO = "IRF"
    FIN_REFRIGERIO = "FRF"

    class Meta(CatalogoModel.Meta):
        db_table = 'asistencia"."tipo_marcacion'
        constraints = [
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]), name="ck_tipo_marcacion_estado_ai"
            ),
        ]


class TipoDispositivo(CatalogoModel):
    """E5Z_TIPO_DISPOSITIVO · WEB, MOV, QRC, MAN, BIO (tabla asistencia.tipo_dispositivo).

    `requiere_ubicacion` = S solo para MOV. BIO se documenta pero queda inactivo en la v1.
    """

    WEB = "WEB"
    MOVIL = "MOV"
    QR = "QRC"
    MANUAL = "MAN"
    BIOMETRICO = "BIO"

    requiere_ubicacion = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.NO
    )

    class Meta(CatalogoModel.Meta):
        db_table = 'asistencia"."tipo_dispositivo'
        constraints = [
            models.CheckConstraint(
                condition=Q(requiere_ubicacion__in=["S", "N"]),
                name="ck_tipo_dispositivo_requiere_ubicacion_sn",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]), name="ck_tipo_dispositivo_estado_ai"
            ),
        ]


class EstadoAsistencia(CatalogoModel):
    """E5Z_ESTADO_ASISTENCIA · PRE, TAR, FAL, FJU, PER, VAC, DME, FER, DES."""

    cuenta_trabajado = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.NO
    )
    cuenta_falta = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.NO
    )

    class Meta(CatalogoModel.Meta):
        db_table = 'asistencia"."estado_asistencia'
        constraints = [
            models.CheckConstraint(
                condition=Q(cuenta_trabajado__in=["S", "N"]),
                name="ck_estado_asistencia_cuenta_trabajado_sn",
            ),
            models.CheckConstraint(
                condition=Q(cuenta_falta__in=["S", "N"]),
                name="ck_estado_asistencia_cuenta_falta_sn",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]), name="ck_estado_asistencia_estado_ai"
            ),
        ]


class TipoPermiso(CatalogoModel):
    """E5Z_TIPO_PERMISO · PCG, PSG, VAC, DME, JUS, LIC (tabla asistencia.tipo_permiso)."""

    con_goce = models.CharField(max_length=1, choices=SiNo.choices, default=SiNo.NO)
    requiere_sustento = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.NO
    )
    estado_resultante = models.ForeignKey(
        EstadoAsistencia,
        on_delete=models.PROTECT,
        related_name="tipos_permiso",
        db_column="estado_resultante",
    )

    class Meta(CatalogoModel.Meta):
        db_table = 'asistencia"."tipo_permiso'
        constraints = [
            models.CheckConstraint(
                condition=Q(con_goce__in=["S", "N"]), name="ck_tipo_permiso_con_goce_sn"
            ),
            models.CheckConstraint(
                condition=Q(requiere_sustento__in=["S", "N"]),
                name="ck_tipo_permiso_requiere_sustento_sn",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]), name="ck_tipo_permiso_estado_ai"
            ),
        ]


# ----------------------------------------------------------------------
# Configuración · Dispositivo (E5M_DISPOSITIVO)
# ----------------------------------------------------------------------
class Dispositivo(AuditoriaModel):
    """E5M_DISPOSITIVO · Punto de marcación por sede (tabla asistencia.dispositivo).

    `codigo` es el identificador que el dispositivo envía en cada marcación;
    es único por empresa. `establecimiento_id` va sin FK en la primera
    migración (core.establecimiento la publica Chapter Back).
    """

    id = models.AutoField(primary_key=True, db_column="dispositivo_id")
    empresa_id = models.BigIntegerField()
    establecimiento_id = models.BigIntegerField()
    tipo_dispositivo = models.ForeignKey(
        TipoDispositivo,
        on_delete=models.PROTECT,
        related_name="dispositivos",
        db_column="tipo_dispositivo",
    )
    codigo = models.CharField(max_length=64)
    nombre = models.CharField(max_length=100)
    estado = models.CharField(
        max_length=1, choices=Estado.choices, default=Estado.ACTIVO
    )

    class Meta:
        db_table = 'asistencia"."dispositivo'
        ordering = ["empresa_id", "codigo"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa_id", "codigo"], name="uq_dispositivo_empresa_codigo"
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]), name="ck_dispositivo_estado_ai"
            ),
        ]

    def __str__(self):
        return f"{self.codigo} · {self.nombre}"

    @property
    def activo(self) -> bool:
        return self.estado == Estado.ACTIVO
