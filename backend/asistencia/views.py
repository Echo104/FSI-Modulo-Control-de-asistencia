"""Vistas del módulo Control de Asistencia.

- HU-01 · Turnos: CRUD con baja lógica.
- HU-02 · Marcaciones: solo POST (y lectura); PUT, PATCH y DELETE responden 405.

Las vistas solo orquestan la petición: validan con el serializer y delegan
las reglas de negocio a `asistencia.services`.
"""
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from asistencia.models import Estado, Marcacion, Turno
from asistencia.paginacion import PaginacionMarcaciones
from asistencia.serializers import MarcacionSerializer, TurnoSerializer
from asistencia.services import consulta as servicio_consulta
from asistencia.services import turnos as servicio_turnos
from asistencia.services.auditoria import obtener_actor, obtener_ip_origen
from asistencia.services.perfil import obtener_perfil

FILTRO_ESTADO_TODOS = "todos"
VALORES_FILTRO_ESTADO = (Estado.ACTIVO.value, Estado.INACTIVO.value, FILTRO_ESTADO_TODOS)

EJEMPLO_PETICION = OpenApiExample(
    "Turno Mañana (lunes a viernes)",
    summary="Crear turno de mañana",
    description="Entrada 08:00, salida 17:00, 10 min de tolerancia, 60 min de refrigerio.",
    value={
        "empresa_id": 1,
        "nombre": "Mañana",
        "hora_entrada": "08:00",
        "hora_salida": "17:00",
        "tolerancia_min": 10,
        "refrigerio_min": 60,
        "cruza_medianoche": "N",
        "dias": [
            {"dia_semana": 1, "laborable": "S"},
            {"dia_semana": 2, "laborable": "S"},
            {"dia_semana": 3, "laborable": "S"},
            {"dia_semana": 4, "laborable": "S"},
            {"dia_semana": 5, "laborable": "S"},
            {"dia_semana": 6, "laborable": "N"},
            {"dia_semana": 7, "laborable": "N"},
        ],
    },
    request_only=True,
)

EJEMPLO_PETICION_NOCHE = OpenApiExample(
    "Turno Noche (cruza medianoche)",
    summary="Crear turno nocturno 22:00 a 06:00",
    value={
        "empresa_id": 1,
        "nombre": "Noche",
        "hora_entrada": "22:00",
        "hora_salida": "06:00",
        "tolerancia_min": 10,
        "refrigerio_min": 45,
        "cruza_medianoche": "S",
        "dias": [{"dia_semana": d, "laborable": "S"} for d in range(1, 6)],
    },
    request_only=True,
)

EJEMPLO_RESPUESTA = OpenApiExample(
    "Turno creado",
    value={
        "id": 1,
        "empresa_id": 1,
        "nombre": "Mañana",
        "hora_entrada": "08:00",
        "hora_salida": "17:00",
        "tolerancia_min": 10,
        "refrigerio_min": 60,
        "cruza_medianoche": "N",
        "estado": "A",
        "dias": [
            {"id": 1, "dia_semana": 1, "laborable": "S"},
            {"id": 2, "dia_semana": 2, "laborable": "S"},
            {"id": 3, "dia_semana": 3, "laborable": "S"},
            {"id": 4, "dia_semana": 4, "laborable": "S"},
            {"id": 5, "dia_semana": 5, "laborable": "S"},
            {"id": 6, "dia_semana": 6, "laborable": "N"},
            {"id": 7, "dia_semana": 7, "laborable": "N"},
        ],
        "creado_en": "2026-11-22T09:15:00-05:00",
        "creado_por": "rrhh.ana",
        "actualizado_en": None,
        "actualizado_por": None,
    },
    response_only=True,
)

EJEMPLO_ERROR_400 = OpenApiExample(
    "Errores de validación",
    value={
        "nombre": ["Ya existe un turno con el nombre «Mañana» en la empresa 1."],
        "hora_salida": [
            "La hora de salida debe ser posterior a la hora de entrada. "
            "Si el turno termina al día siguiente, envíe cruza_medianoche = S."
        ],
        "tolerancia_min": ["Asegúrese de que este valor es menor o igual a 120."],
        "dias": ["El día de la semana no puede repetirse en el mismo turno: 1 (lunes)."],
    },
    response_only=True,
    status_codes=["400"],
)

PARAMETRO_ESTADO = OpenApiParameter(
    name="estado",
    type=str,
    location=OpenApiParameter.QUERY,
    enum=list(VALORES_FILTRO_ESTADO),
    description=(
        "Filtra por estado del turno. `A` = activos (por defecto), "
        "`I` = dados de baja, `todos` = ambos."
    ),
    required=False,
)

PARAMETRO_EMPRESA = OpenApiParameter(
    name="empresa_id",
    type=int,
    location=OpenApiParameter.QUERY,
    description="Devuelve solo los turnos de esa empresa.",
    required=False,
)


@extend_schema_view(
    list=extend_schema(
        summary="Listar turnos",
        description=(
            "Lista los turnos de la empresa. Por defecto solo devuelve los **activos** "
            "(estado A); los dados de baja se consultan con `?estado=I` o `?estado=todos` (CA-07, CA-08)."
        ),
        parameters=[PARAMETRO_ESTADO, PARAMETRO_EMPRESA],
        responses={200: TurnoSerializer(many=True), 400: OpenApiResponse(description="Filtro inválido")},
        tags=["Turnos"],
    ),
    create=extend_schema(
        summary="Crear turno",
        description=(
            "Crea un turno con sus días. El turno queda activo (estado A) con `creado_en` "
            "y `creado_por` completos (CA-01). Reglas: nombre único por empresa y sin `| / \\` "
            "(CA-02, CA-09); si `hora_salida` es anterior a `hora_entrada` debe enviarse "
            "`cruza_medianoche = S` (CA-03); tolerancia 0-120 y refrigerio 0-180 (CA-04); "
            "días 1 = lunes … 7 = domingo sin repetir (CA-05).\n\n"
            "Mientras no haya autenticación, el actor de auditoría se toma de la cabecera "
            "`X-Usuario`; si falta se registra `sistema`."
        ),
        examples=[EJEMPLO_PETICION, EJEMPLO_PETICION_NOCHE, EJEMPLO_RESPUESTA, EJEMPLO_ERROR_400],
        responses={201: TurnoSerializer, 400: OpenApiResponse(description="Datos inválidos")},
        tags=["Turnos"],
    ),
    retrieve=extend_schema(
        summary="Detalle de un turno",
        description="Devuelve el turno (activo o inactivo) con sus días vigentes (CA-08).",
        examples=[EJEMPLO_RESPUESTA],
        tags=["Turnos"],
    ),
    update=extend_schema(
        summary="Editar turno (completo)",
        description=(
            "Reemplaza todos los campos. Si se envía `dias`, los días quedan exactamente como "
            "la lista recibida (los que ya no vienen pasan a estado I). Actualiza "
            "`actualizado_en` y `actualizado_por`; el `id` no cambia (CA-06)."
        ),
        examples=[EJEMPLO_PETICION, EJEMPLO_RESPUESTA, EJEMPLO_ERROR_400],
        tags=["Turnos"],
    ),
    partial_update=extend_schema(
        summary="Editar turno (parcial)",
        description="Modifica solo los campos enviados. Actualiza `actualizado_en` y `actualizado_por` (CA-06).",
        examples=[
            OpenApiExample(
                "Cambiar tolerancia",
                value={"tolerancia_min": 15},
                request_only=True,
            ),
            EJEMPLO_RESPUESTA,
        ],
        tags=["Turnos"],
    ),
    destroy=extend_schema(
        summary="Dar de baja un turno (baja lógica)",
        description=(
            "No borra el registro: cambia `estado` a I. El turno deja de aparecer en el listado "
            "por defecto y no puede asignarse a nuevos trabajadores (CA-07). "
            "Si ya estaba dado de baja, la operación es idempotente."
        ),
        responses={204: OpenApiResponse(description="Turno dado de baja")},
        tags=["Turnos"],
    ),
)
class TurnoViewSet(viewsets.ModelViewSet):
    """CRUD de turnos con baja lógica. Endpoints: /api/asistencia/turnos/."""

    serializer_class = TurnoSerializer
    queryset = Turno.objects.all().prefetch_related("dias")
    pagination_class = None
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    # ------------------------------------------------------------------
    # Consulta
    # ------------------------------------------------------------------
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != "list":
            # Detalle, edición y baja operan sobre cualquier turno, activo o no.
            return queryset

        estado = (self.request.query_params.get("estado") or Estado.ACTIVO.value).strip()
        if estado.lower() == FILTRO_ESTADO_TODOS:
            estado = FILTRO_ESTADO_TODOS
        else:
            estado = estado.upper()
        if estado not in VALORES_FILTRO_ESTADO:
            raise ValidationError(
                {"estado": ["Valor inválido. Use A (activos), I (inactivos) o todos."]}
            )
        if estado != FILTRO_ESTADO_TODOS:
            queryset = queryset.filter(estado=estado)

        empresa_id = self.request.query_params.get("empresa_id")
        if empresa_id not in (None, ""):
            if not empresa_id.isdigit():
                raise ValidationError({"empresa_id": ["Debe ser un número entero positivo."]})
            queryset = queryset.filter(empresa_id=int(empresa_id))

        return queryset.order_by("nombre")

    # ------------------------------------------------------------------
    # Escritura (el actor de auditoría viaja al serializer)
    # ------------------------------------------------------------------
    def perform_create(self, serializer):
        serializer.save(actor=obtener_actor(self.request))

    def perform_update(self, serializer):
        serializer.save(actor=obtener_actor(self.request))

    def destroy(self, request, *args, **kwargs):
        turno = self.get_object()
        servicio_turnos.dar_de_baja_turno(turno, obtener_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


# ======================================================================
# HU-02 · Marcaciones
# ======================================================================
EJEMPLO_MARCACION_PETICION = OpenApiExample(
    "Marcar entrada desde la web",
    summary="Contrato mínimo: trabajador, tipo y código de dispositivo",
    description="La fecha y hora NO se envían: las fija el servidor (CA-02).",
    value={"trabajador": 1, "tipo_marcacion": "ENT", "dispositivo": "WEB-01"},
    request_only=True,
)

EJEMPLO_MARCACION_MOVIL = OpenApiExample(
    "Marcar salida desde el móvil con coordenadas",
    value={
        "trabajador": 1,
        "tipo_marcacion": "SAL",
        "dispositivo": "MOV-01",
        "latitud": -16.409047,
        "longitud": -71.537451,
        "observacion": "Salida desde obra",
    },
    request_only=True,
)

EJEMPLO_MARCACION_RESPUESTA = OpenApiExample(
    "Marcación registrada",
    value={
        "id": 9,
        "empresa_id": 1,
        "trabajador": 1,
        "trabajador_nombre": "QUISPE MAMANI, ANA",
        "tipo_marcacion": "ENT",
        "fecha_hora": "2026-11-29T08:02:11.483201-05:00",
        "dispositivo": "WEB-01",
        "dispositivo_nombre": "Portal web",
        "tipo_dispositivo": "WEB",
        "es_manual": "N",
        "observacion": None,
        "latitud": None,
        "longitud": None,
        "ip_origen": "190.236.10.4",
        "creado_en": "2026-11-29T08:02:11.483201-05:00",
        "creado_por": "ana.quispe",
    },
    response_only=True,
)

EJEMPLO_MARCACION_ERROR_400 = OpenApiExample(
    "Errores de validación",
    value={
        "tipo_marcacion": ["Tipo de marcación «XYZ» no válido. Use uno de: ENT, FRF, IRF, SAL."],
        "dispositivo": ["El dispositivo «WEB-99» está inactivo y no acepta marcaciones."],
        "observacion": ["No se admiten los caracteres | / \\ en este campo."],
        "longitud": ["La longitud es obligatoria cuando se envía latitud."],
        "es_manual": ["En este sprint solo se aceptan marcaciones automáticas (es_manual = N). ..."],
        "non_field_errors": [
            "Ya se registró una marcación ENT de este trabajador hace 12 s "
            "(ventana anti-duplicado de 120 s): se considera el mismo evento."
        ],
    },
    response_only=True,
    status_codes=["400"],
)


PARAMETROS_CONSULTA = [
    OpenApiParameter(
        name="trabajador_id",
        type=int,
        location=OpenApiParameter.QUERY,
        required=False,
        description=(
            "Trabajador a consultar. Un trabajador solo puede consultarse a sí mismo (403 en otro caso); "
            "RR.HH. puede omitirlo para ver toda su empresa."
        ),
    ),
    OpenApiParameter(
        name="desde", type=str, location=OpenApiParameter.QUERY, required=True,
        description="Primer día del rango, AAAA-MM-DD, en hora de Lima (inclusivo).",
    ),
    OpenApiParameter(
        name="hasta", type=str, location=OpenApiParameter.QUERY, required=True,
        description="Último día del rango, AAAA-MM-DD, en hora de Lima (inclusivo).",
    ),
    OpenApiParameter(
        name="empresa_id", type=int, location=OpenApiParameter.QUERY, required=False,
        description="Solo RR.HH.: empresa cuyas marcaciones se consultan cuando no se indica trabajador_id.",
    ),
]

EJEMPLO_CONSULTA_RESPUESTA = OpenApiExample(
    "Página de marcaciones",
    value={
        "count": 52,
        "next": "http://localhost:8000/api/asistencia/marcaciones/?trabajador_id=1&desde=2026-11-01&hasta=2026-11-30&page=2",
        "previous": None,
        "results": [EJEMPLO_MARCACION_RESPUESTA.value],
    },
    response_only=True,
)


@extend_schema_view(
    list=extend_schema(
        summary="Consultar marcaciones por rango de fechas",
        description=(
            "Lista las marcaciones de un trabajador entre `desde` y `hasta` (ambos inclusivos, "
            "interpretados en hora de Lima: una marcación a las 23:30 del último día aparece aunque "
            "en UTC ya sea el día siguiente), ordenadas por `fecha_hora` ascendente y paginadas "
            "(CA-01, CA-02, CA-06). Sin marcaciones responde 200 con `results` vacío (CA-04).\n\n"
            "Errores: 400 si falta un parámetro, una fecha es inválida o `desde` > `hasta` (CA-03); "
            "404 si el trabajador no existe (CA-05); 403 si quien consulta no es RR.HH. y pide a otro "
            "trabajador (CA-07).\n\n"
            "Identidad provisional mientras no haya autenticación: cabeceras `X-Trabajador` (id del "
            "trabajador de la sesión) y `X-Perfil: RRHH` (perfil de RR.HH.). Con login, el perfil RR.HH. "
            "lo da el grupo de Django configurado en `ASISTENCIA_GRUPO_RRHH` o `is_staff`."
        ),
        parameters=PARAMETROS_CONSULTA,
        examples=[EJEMPLO_CONSULTA_RESPUESTA],
        responses={
            200: MarcacionSerializer(many=True),
            400: OpenApiResponse(description="Parámetros inválidos"),
            403: OpenApiResponse(description="Sin permiso para consultar a ese trabajador"),
            404: OpenApiResponse(description="Trabajador inexistente"),
        },
        tags=["Marcaciones"],
    ),
    create=extend_schema(
        summary="Registrar una marcación",
        description=(
            "Inserta un evento crudo e **inmutable** de marcación. La fecha y hora la fija el "
            "servidor en UTC y se devuelve en hora de Lima (CA-01, CA-02).\n\n"
            "Reglas: tipo ENT/SAL/IRF/FRF activo (CA-05); dispositivo activo de la empresa del "
            "trabajador (CA-06); observación sin `| / \\` y de hasta 200 caracteres (CA-07); "
            "coordenadas solo en método móvil, en rango y siempre latitud con longitud (CA-08); "
            "en método web se guarda la IP de origen (CA-10); solo `es_manual = N` (CA-11); el "
            "trabajador debe estar vigente en la fecha (CA-12). Dos marcaciones del mismo tipo "
            "dentro de la ventana anti-duplicado cuentan como una: la segunda responde 400 (CA-03, CA-04).\n\n"
            "Mientras no haya autenticación, el actor de auditoría se toma de la cabecera `X-Usuario`."
        ),
        examples=[
            EJEMPLO_MARCACION_PETICION,
            EJEMPLO_MARCACION_MOVIL,
            EJEMPLO_MARCACION_RESPUESTA,
            EJEMPLO_MARCACION_ERROR_400,
        ],
        responses={201: MarcacionSerializer, 400: OpenApiResponse(description="Datos inválidos")},
        tags=["Marcaciones"],
    ),
    retrieve=extend_schema(
        summary="Detalle de una marcación",
        description="Devuelve una marcación registrada. No existe edición ni borrado: PUT, PATCH y DELETE responden 405 (CA-09).",
        examples=[EJEMPLO_MARCACION_RESPUESTA],
        tags=["Marcaciones"],
    ),
)
class MarcacionViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Marcaciones: solo inserción y lectura. Endpoint: /api/asistencia/marcaciones/."""

    serializer_class = MarcacionSerializer
    queryset = Marcacion.objects.select_related("dispositivo", "dispositivo__tipo_dispositivo")
    pagination_class = PaginacionMarcaciones
    # CA-09: sin PUT, PATCH ni DELETE → DRF responde 405 Method Not Allowed.
    http_method_names = ["get", "post", "head", "options"]

    # ------------------------------------------------------------------
    # Consulta (HU-03)
    # ------------------------------------------------------------------
    def get_queryset(self):
        if self.action != "list":
            return super().get_queryset()
        # CA-07: el trabajador ve solo las suyas; RR.HH. las de su empresa.
        return servicio_consulta.consultar_marcaciones(
            self.request.query_params, obtener_perfil(self.request)
        )

    def get_object(self):
        marcacion = super().get_object()
        servicio_consulta.verificar_acceso(marcacion, obtener_perfil(self.request))
        return marcacion

    def paginate_queryset(self, queryset):
        pagina = super().paginate_queryset(queryset)
        if pagina is not None:
            self._nombres = servicio_consulta.nombres_trabajadores(pagina)
        return pagina

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        nombres = getattr(self, "_nombres", None)
        if nombres is not None:
            contexto["nombres_trabajadores"] = nombres
        return contexto

    def perform_create(self, serializer):
        serializer.save(
            actor=obtener_actor(self.request),
            ip_origen=obtener_ip_origen(self.request),
        )
