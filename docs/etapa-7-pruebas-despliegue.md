# Etapa 7: pruebas y despliegue

## Seguridad y controles

- Permisos y alcance comprobados en servidor para cuentas, billeteras, solicitudes, partidas y auditoría.
- Las apuestas y solicitudes usan tokens de idempotencia. Los saldos se operan dentro de transacciones; las partidas bloquean la fila de billetera.
- Las transacciones, la auditoría y el historial de partidas rechazan cambios desde los modelos; migraciones PostgreSQL agregan triggers para impedir `UPDATE` y `DELETE` directos.
- Se bloquea el inicio de sesión después de 10 intentos fallidos por IP durante 15 minutos. La clave de IP se guarda como HMAC, no como dirección en claro. En Vercel se usa su cabecera `X-Real-IP`; en despliegue directo se usa la IP de conexión y se ignoran cabeceras reenviadas sin verificar.
- CEO y administradores deben configurar TOTP con una app autenticadora antes de acceder a las funciones administrativas. Pueden usar códigos de respaldo si pierden el dispositivo; los jugadores conservan el acceso de un solo factor.
- `/health/` prueba la conexión a la base y responde 503 si no está disponible. Si falla la base, no se permite liquidar una apuesta ni cambiar saldos.
- CSRF, validación del backend, hash de contraseñas, cookies seguras en producción y cierre de sesión por POST.

## Pruebas automatizadas

La suite del proyecto cubre permisos, idempotencia, saldos, transiciones de carga/retiro, pagos y apuestas, fallos de credenciales, salud de base y cifrado/restauración del archivo de backup. Ejecutar con PostgreSQL local:

```powershell
docker compose exec -e PYTHONPATH=/app web python casino_virtual/manage.py test tests
docker compose exec -e PYTHONPATH=/app web python casino_virtual/manage.py makemigrations --check --dry-run
docker compose exec -e PYTHONPATH=/app web python casino_virtual/manage.py check
```

Con los valores de producción cargados, ejecutá además `python casino_virtual/manage.py check --deploy` para revisar los ajustes de cookies, HTTPS, hosts y cabeceras de seguridad.

La prueba automatizada de backups usa un `pg_dump` simulado para probar cifrado, integridad y descifrado. Antes de producción hay que restaurar una copia real en una base desechable y verificarla.

## Vercel

Vercel encuentra el `manage.py` dentro de `casino_virtual/`. Para que lo importe durante el build, el proyecto debe tener `DJANGO_SECRET_KEY` disponible tanto en build como en runtime. PostgreSQL requiere `DATABASE_URL` o una de las variables URL admitidas; un filesystem local no persiste datos. La guía y el error de variable faltante están en [infraestructura-etapa-1.md](infraestructura-etapa-1.md).

Las migraciones del ambiente elegido se ejecutan antes de servir tráfico. La copia de seguridad periódica de Docker Compose no corre en Vercel, por lo que se debe configurar en el proveedor de PostgreSQL o en un proceso externo y conservar una copia fuera del servidor principal.

## Verificaciones pendientes de entorno

La suite de Django puede usar SQLite en memoria para validar la lógica. Para liberar el despliegue aún se debe comprobar con Docker/PostgreSQL real el bloqueo de filas, los triggers inmutables, la persistencia al reiniciar y una restauración real. También se deben cargar `DJANGO_SECRET_KEY` y `DATABASE_URL` en Vercel y generar un despliegue nuevo.
