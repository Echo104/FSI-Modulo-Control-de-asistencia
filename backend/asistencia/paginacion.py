"""Paginación de la consulta de marcaciones (HU-03, CA-06).

Páginas de `ASISTENCIA_TAMANO_PAGINA` elementos (propuesta del PO: 50). La
respuesta indica el total (`count`) y cómo pedir la siguiente página (`next`).
"""
from django.conf import settings
from rest_framework.pagination import PageNumberPagination


class PaginacionMarcaciones(PageNumberPagination):
    page_size = int(getattr(settings, "ASISTENCIA_TAMANO_PAGINA", 50))
    page_size_query_param = "page_size"
    max_page_size = 500
    page_query_description = "Número de página (la primera es 1)."
    page_size_query_description = "Tamaño de página; por defecto el configurado en el servidor."
