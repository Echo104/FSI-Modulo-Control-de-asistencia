# Verificación de Turnos contra la API real

**Issue:** #13 (HU-01, pantalla de Turnos)

**Fecha de la prueba:** 30/11/2026

**Alcance:** navegador → Vite → Django REST Framework → PostgreSQL, en un entorno local aislado.

## Cómo reproducirla en QA

1. Desde `main`, configura la base de datos según el `README.md` de la raíz, aplica `python manage.py migrate` y ejecuta `python manage.py runserver` desde `backend/`.
2. Comprueba que `http://localhost:8000/api/docs/` muestra la ruta `/api/asistencia/turnos/`.
3. Copia `frontend/.env.example` a `frontend/.env.local` y establece:

   ```dotenv
   VITE_API_MODE=api
   VITE_API_BASE_URL=/api/asistencia
   VITE_API_PROXY_TARGET=http://localhost:8000
   VITE_PRUEBA_EMPRESA_ID=1
   ```

   `1` es un identificador de empresa **solo para la base de prueba**. Sustitúyelo si QA usa otra empresa. Estas variables no son credenciales; no pongas contraseñas ni tokens en variables `VITE_*`.
4. Ejecuta `npm ci` y `npm run dev` desde `frontend/`. Abre `http://localhost:5173/turnos` y la pestaña **Red** del navegador. No debe aparecer el aviso «Modo demostración».
5. Repite los casos siguientes. Usa nombres nuevos para evitar choques con datos de otra prueba.

## Casos ejecutados y resultado observado

| Caso | Acción desde la pantalla | Resultado observado | HTTP |
|---|---|---|---|
| Listado inicial | Abrir Turnos con filtro Activos | Lista vacía, sin error de conexión | GET 200 |
| Crear | Registrar un turno de 08:00 a 17:00, tolerancia 10 min, refrigerio 60 min y lunes a viernes | Aviso «Turno creado»; aparece activo con sus días y horario | POST 201; GET 200 |
| Editar | Cambiar tolerancia a 15 min y añadir sábado | Aviso «Cambios guardados»; la tabla muestra 15 min y sábado | GET detalle 200; PUT 200; GET lista 200 |
| Validación del servidor | Intentar crear otro turno con el mismo nombre y empresa | Error 400 legible junto al campo Nombre; no se crea un segundo registro | POST 400 |
| Baja lógica | Confirmar «Dar de baja» | Desaparece de Activos y aparece en Inactivos con estado I | DELETE 204; GET 200 |

Los códigos anteriores proceden de las solicitudes registradas por Django durante la prueba manual, y los resultados visuales se comprobaron en el navegador. En la base aislada quedó un solo turno de prueba con estado `I`, tolerancia `15` y refrigerio `60`. Se usó PostgreSQL 18 local; el proyecto documenta PostgreSQL 16 en Docker para el entorno habitual del equipo.

## Límites conocidos

- La prueba cubre **Turnos**. No confirma Marcaciones, Consulta ni el módulo completo.
- Todavía no hay autenticación ni empresa asociada a una sesión real. `VITE_PRUEBA_EMPRESA_ID` permite probar Turnos localmente, pero no sustituye una regla de autorización en el servidor.
- La baja es lógica: conserva el registro con estado `I`.
- El frontend arranca en modo demostración si no se configura `.env.local` como se indicó arriba.

## Comprobaciones automáticas

En esta revisión, `npm run build`, `npm run lint` y `npm test` terminaron correctamente; Vitest aprobó 71 pruebas. `pytest -q` aprobó las 79 pruebas del backend con la base aislada. Las pruebas del frontend simulan `fetch`, por lo que el resultado desde el navegador contra Django se documenta en la tabla anterior.
