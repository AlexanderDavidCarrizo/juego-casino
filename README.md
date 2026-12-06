# Oro Negro · Casino virtual

Plataforma Django de juego individual con **fichas ficticias**. No integra pagos, depósitos bancarios ni retiros de dinero real. La modalidad multijugador no está habilitada.

## Requisitos

- Docker Desktop con Docker Compose v2.
- Git.

## Inicio local

1. Copiá `.env.example` a `.env` y reemplazá las claves y contraseñas de ejemplo. No compartas ni subas `.env` a Git.
2. Desde la raíz del repositorio, iniciá la aplicación:

   ```powershell
   docker compose up --build -d
   docker compose ps
   ```

3. Creá la primera cuenta propietaria:

   ```powershell
   docker compose exec web python casino_virtual/manage.py createsuperuser
   ```

   Esa cuenta queda como CEO. La aplicación está en `http://localhost:8000/` y el estado de la base en `http://localhost:8000/health/`.

Para detenerla sin borrar PostgreSQL: `docker compose stop`. `docker compose down` conserva el volumen; no uses `docker compose down -v` si querés conservar los datos.

## Módulos

- `accounts`: acceso, CEO/administradores/jugadores, baja lógica y segundo factor obligatorio para roles administrativos.
- `wallets` y `transactions`: fichas, ajustes e historial inmutable.
- `requests_manager`: solicitudes de carga/retiro fuera de la plataforma.
- `games`: ruleta, tragamonedas, dados e historial individual.
- `audit`: registro de acciones administrativas y de solicitudes.
- `multiplayer`: solo el esquema futuro; sin rutas ni operaciones habilitadas.
- `docs`: configuración y guía por etapas.

## Pruebas

```powershell
docker compose exec -e PYTHONPATH=/app web python casino_virtual/manage.py test tests
docker compose exec -e PYTHONPATH=/app web python casino_virtual/manage.py makemigrations --check --dry-run
docker compose exec -e PYTHONPATH=/app web python casino_virtual/manage.py check
```

La base oficial es PostgreSQL. La suite puede validar lógica con una base SQLite temporal; antes de producción se deben completar las verificaciones de PostgreSQL y restaurar un backup real en una base desechable.

## Despliegue

Para Vercel, configurá `DJANGO_SECRET_KEY` y `DATABASE_URL` como variables privadas de los ambientes necesarios antes del build. El error `Definí DJANGO_SECRET_KEY en el entorno` se corrige en el panel de Vercel; no se agrega una clave fija al repositorio. Consultá [infraestructura etapa 1](docs/infraestructura-etapa-1.md) para Vercel, PostgreSQL, copias cifradas y restauración.

La copia automática de Docker Compose no se ejecuta en Vercel: configurá backups del proveedor PostgreSQL y conservá otra copia fuera del servidor principal.
