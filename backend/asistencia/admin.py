from django.contrib import admin

from .models import (
    Dispositivo,
    EstadoAsistencia,
    TipoDispositivo,
    TipoMarcacion,
    TipoPermiso,
    Turno,
    TurnoDia,
)


class TurnoDiaInline(admin.TabularInline):
    model = TurnoDia
    extra = 0
    fields = ("dia_semana", "laborable", "estado", "creado_por")


@admin.register(Turno)
class TurnoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "empresa_id",
        "nombre",
        "hora_entrada",
        "hora_salida",
        "tolerancia_min",
        "refrigerio_min",
        "cruza_medianoche",
        "estado",
    )
    list_filter = ("estado", "empresa_id", "cruza_medianoche")
    search_fields = ("nombre",)
    readonly_fields = ("creado_en", "actualizado_en")
    inlines = [TurnoDiaInline]


class CatalogoAdmin(admin.ModelAdmin):
    """Catálogos: se editan y se inactivan, nunca se borran (baja lógica)."""

    list_display = ("codigo", "descripcion", "estado")
    list_filter = ("estado",)
    search_fields = ("codigo", "descripcion")
    readonly_fields = ("creado_en", "actualizado_en")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TipoMarcacion)
class TipoMarcacionAdmin(CatalogoAdmin):
    pass


@admin.register(TipoDispositivo)
class TipoDispositivoAdmin(CatalogoAdmin):
    list_display = ("codigo", "descripcion", "requiere_ubicacion", "estado")


@admin.register(EstadoAsistencia)
class EstadoAsistenciaAdmin(CatalogoAdmin):
    list_display = ("codigo", "descripcion", "cuenta_trabajado", "cuenta_falta", "estado")


@admin.register(TipoPermiso)
class TipoPermisoAdmin(CatalogoAdmin):
    list_display = (
        "codigo",
        "descripcion",
        "con_goce",
        "requiere_sustento",
        "estado_resultante",
        "estado",
    )


@admin.register(Dispositivo)
class DispositivoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "empresa_id",
        "establecimiento_id",
        "codigo",
        "nombre",
        "tipo_dispositivo",
        "estado",
    )
    list_filter = ("estado", "empresa_id", "tipo_dispositivo")
    search_fields = ("codigo", "nombre")
    readonly_fields = ("creado_en", "actualizado_en")

    def has_delete_permission(self, request, obj=None):
        return False
