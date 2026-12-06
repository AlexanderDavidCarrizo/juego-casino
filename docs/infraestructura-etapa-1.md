# Etapa 1: infraestructura

## Componentes

- Django 5.2 con PostgreSQL 17 y una imagen Docker de la aplicación.
- Un volumen Docker nombrado conserva los datos de PostgreSQL al reiniciar o recrear contenedores.
- El contenedor de backups usa PostgreSQL 17 para que `pg_dump` y `pg_restore` coincidan con la versión del servidor.
- Django ejecuta las migraciones antes de iniciar Gunicorn. El usuario base propio queda configurado desde el comienzo para que las migraciones posteriores de roles no requieran cambiar el modelo de autenticación.
- El servicio `backup` genera un `pg_dump` cifrado con AES-256-GCM cada 24 horas, conserva 30 días y elimina backups vencidos. El intervalo, retención y ubicación se pueden configurar.
- `scripts/restore.py` valida el cifrado y repone el dump a una base de destino con confirmación explícita.

## Inicio local

1. Instalá Docker Desktop con Docker Compose v2.
2. Copiá `.env.example` a `.env`.
3. Generá secretos privados y reemplazá los valores de ejemplo. Este bloque de PowerShell imprime valores aleatorios: usá uno para Django, otro para la contraseña PostgreSQL y el de 32 bytes para `BACKUP_ENCRYPTION_KEY`.

   ```powershell
   $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
   $djangoBytes = New-Object byte[] 48
   $rng.GetBytes($djangoBytes)
   [Convert]::ToBase64String($djangoBytes)
   $passwordBytes = New-Object byte[] 32
   $rng.GetBytes($passwordBytes)
   [Convert]::ToBase64String($passwordBytes)
   $backupBytes = New-Object byte[] 32
   $rng.GetBytes($backupBytes)
   [Convert]::ToBase64String($backupBytes)
   $rng.Dispose()
   ```

   Usá una clave distinta por entorno. Guardá `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` y `BACKUP_ENCRYPTION_KEY` fuera de Git y conservá una copia protegida de la clave de backup. Sin esa clave los backups no se pueden restaurar.

4. Elegí `BACKUP_HOST_DIR` para ubicar las copias. Para recuperación ante la falla del servidor, configurá una carpeta de otro disco o almacenamiento externo montado; `./backups` sirve solamente para desarrollo y comparte el riesgo del equipo principal.
5. Desde la raíz del repositorio, iniciá:

   ```powershell
   docker compose up --build -d
   docker compose ps
   docker compose exec web python casino_virtual/manage.py createsuperuser
   ```

   La aplicación queda en `http://localhost:8000/health/`. El primer superusuario es el CEO inicial. Para ver logs: `docker compose logs -f web backup`.
   Para detener los servicios: `docker compose stop`. `docker compose down` elimina los contenedores y conserva el volumen de PostgreSQL.

## Comprobar persistencia

Después de que la base quede healthy, comprobá las migraciones y la conexión:

```powershell
docker compose exec web python casino_virtual/manage.py showmigrations
docker compose exec db psql -U casino_app -d casino -c "SELECT count(*) FROM django_migrations;"
docker compose restart db
docker compose exec db psql -U casino_app -d casino -c "SELECT count(*) FROM django_migrations;"
```

La segunda consulta debe mostrar el mismo conteo. No uses `docker compose down -v`: `-v` elimina el volumen persistente.

## Backup y restauración

El primer backup se ejecuta al iniciar el servicio y después según `BACKUP_INTERVAL_SECONDS`. Revisá `docker compose logs backup` y comprobá que se creen archivos `casino-*.dump.enc` en `BACKUP_HOST_DIR`.

Para restaurar, detené la aplicación, copiá el backup elegido a la ubicación configurada y usá una base de destino existente. La restauración limpia los objetos incluidos en ese dump; preferí una base vacía o de recuperación. Antes, hacé y guardá aparte un backup del estado actual.

```powershell
docker compose stop web
docker compose run --rm --no-deps backup python3 scripts/restore.py /backups/casino-AAAAMMDDTHHMMSSZ.dump.enc --target-database casino --confirm-target casino
docker compose up -d web
```

Para una prueba de recuperación periódica, restaurá primero en una base desechable, revisá que las tablas y los datos esperados estén disponibles, y documentá fecha, archivo y resultado. No consideres probado un backup hasta haber completado una restauración.

## Despliegue de Django en Vercel

Vercel detecta `manage.py` y necesita `DJANGO_SECRET_KEY` durante el build y en producción. Generá claves distintas para Production y Preview con `python -c "import secrets; print(secrets.token_urlsafe(50))"` y guardalas en **Project → Settings → Environment Variables**; no las agregues al repositorio. Después de guardar variables, creá un despliegue nuevo.

Para PostgreSQL, configurá `DATABASE_URL` o `POSTGRES_URL` con la cadena privada de un proveedor externo. Usá una base aislada para Preview y otra para Production; no apuntes los previews a la base de producción. Si no tenés una base de preview, no habilites deployments Preview con escritura. La configuración también admite las variables separadas `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DB_HOST` y `DB_PORT`. En Vercel se fuerza TLS para las conexiones por URL y se deshabilita el reuso persistente de conexiones por defecto; `DB_CONN_MAX_AGE` permite cambiar ese límite.

`VERCEL_URL` y `VERCEL_PROJECT_PRODUCTION_URL` se agregan automáticamente a los hosts y orígenes CSRF confiables. Agregá cualquier dominio personalizado en `DJANGO_ALLOWED_HOSTS` y `DJANGO_CSRF_TRUSTED_ORIGINS`. Las migraciones deben ejecutarse contra la base externa antes de servir la aplicación. Con el repositorio vinculado a Vercel y las dependencias instaladas localmente, ejecutá la migración de producción así:

```powershell
$env:VERCEL = "1"
vercel env run -e production -- python casino_virtual/manage.py migrate --noinput
```

El servicio de backups de Docker Compose no se ejecuta en Vercel; configurá backups en el proveedor de PostgreSQL o un proceso programado externo.

## Seguridad operativa

### Corregir `Failed to read Django application settings` en Vercel

Si el log termina en `Definí DJANGO_SECRET_KEY en el entorno`, Django se detectó y Vercel está importando `config/settings.py`, pero el proyecto no tiene esa variable en el ambiente del build. No se debe quitar la validación ni agregar una clave fija al repositorio.

1. Generá una clave localmente con `python -c "import secrets; print(secrets.token_urlsafe(50))"`.
2. En Vercel abrí **Project → Settings → Environment Variables** y creá `DJANGO_SECRET_KEY` con una clave distinta en **Production** y **Preview** (también Development si usás `vercel dev`).
3. En el mismo panel agregá `DATABASE_URL` para esos ambientes; la base de Preview debe estar aislada de Production.
4. Guardá los cambios y creá un despliegue nuevo. Vercel aplica las variables a los builds y despliegues nuevos; los deployments anteriores no se actualizan.

La variable debe estar disponible durante el build porque Vercel ejecuta `manage.py` para descubrir los settings y la aplicación WSGI. El mensaje mostrado no indica un problema en `manage.py`: falta la variable configurada en Vercel. La clave nunca debe copiarse a Git ni a un archivo público.

- [Guía oficial de Django en Vercel](https://vercel.com/docs/frameworks/full-stack/django)
- [Variables de entorno en Vercel](https://vercel.com/docs/environment-variables)

- No publiques `.env`, la clave de cifrado ni los dumps descifrados.
- Usá un destino externo al servidor para las copias fuera del sitio; montarlo en otra ruta del mismo disco no protege ante la pérdida de ese disco.
- Restringí el acceso al destino externo y conservá la clave de cifrado en un gestor de secretos separado.
- Antes de exponer el servicio, configurá `DJANGO_DEBUG=false`, los hosts y orígenes HTTPS reales, TLS en el proxy y una política de almacenamiento de claves. En Vercel, `VERCEL=1` activa redirección HTTPS y HSTS de un año por defecto; `DJANGO_SECURE_SSL_REDIRECT` y `DJANGO_SECURE_HSTS_SECONDS` permiten ajustar esos valores. En otros hosts, activá HSTS solo después de confirmar HTTPS.

