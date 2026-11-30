-- =====================================================================
-- ERP FSI · Módulo Control de Asistencia · Datos de prueba (Sprint 1)
-- ---------------------------------------------------------------------
-- Equivalente SQL de:  python manage.py cargar_datos_prueba
-- Requiere 01_estructura.sql (o `python manage.py migrate`) aplicado.
-- Los catálogos (tipo_marcacion, tipo_dispositivo, estado_asistencia,
-- tipo_permiso) los carga la migración 0002; aquí solo van datos de demo.
-- Idempotente: usa ON CONFLICT DO NOTHING.
-- =====================================================================

BEGIN;

-- Las tablas provisionales de la app core de Django se crean sin esquema
-- explícito: quedan en el esquema por defecto del usuario (search_path).
SET search_path TO asistencia, public;

-- Sede provisional (core.establecimiento la publica Chapter Back; el
-- repositorio tiene una versión mínima en la app core de Django).
INSERT INTO core_establecimiento (id, codigo_anexo, nombre, direccion, activo)
VALUES (1, '0000', 'Sede principal', 'Arequipa', TRUE)
ON CONFLICT (id) DO NOTHING;

-- Trabajadores provisionales (core.trabajador la publica Personal).
INSERT INTO core_trabajador
    (id, empresa_id, codigo, tipo_documento, numero_documento, apellidos_nombres,
     fecha_ingreso, fecha_cese, establecimiento_id, centro_costo_id, activo)
VALUES
    (1, 1, 'T0001', '1', '12345678', 'QUISPE MAMANI, ANA', DATE '2024-01-02', NULL, 1, NULL, TRUE),
    (2, 1, 'T0002', '1', '87654321', 'ROJAS PAZ, LUIS',    DATE '2025-03-01', NULL, 1, NULL, TRUE)
ON CONFLICT (id) DO NOTHING;

-- Dispositivos de la empresa 1 (código único por empresa; es lo que envía el cliente).
INSERT INTO asistencia.dispositivo
    (empresa_id, establecimiento_id, tipo_dispositivo, codigo, nombre, estado, creado_en, creado_por)
VALUES
    (1, 1, 'WEB', 'WEB-01', 'Portal web de asistencia', 'A', now(), 'datos_prueba'),
    (1, 1, 'MOV', 'MOV-01', 'Aplicación móvil',          'A', now(), 'datos_prueba'),
    (1, 1, 'QRC', 'QR-01',  'Lector QR sede principal',  'A', now(), 'datos_prueba')
ON CONFLICT ON CONSTRAINT uq_dispositivo_empresa_codigo DO NOTHING;

-- Ajusta las secuencias si se insertaron ids explícitos.
SELECT setval(pg_get_serial_sequence('core_establecimiento', 'id'), (SELECT MAX(id) FROM core_establecimiento));
SELECT setval(pg_get_serial_sequence('core_trabajador', 'id'), (SELECT MAX(id) FROM core_trabajador));

COMMIT;
