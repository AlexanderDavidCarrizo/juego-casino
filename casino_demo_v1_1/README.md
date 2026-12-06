# ORO NEGRO — Demo 1 (ruleta jugable con fichas ficticias)

Esta es una demo local para probar cuentas, roles, paneles y una ruleta europea de un solo cero. **Las fichas son puntos ficticios sin valor monetario. No hay depósitos, retiros, transferencias, premios en dinero ni conversión a dinero.** No usar para apuestas reales.

## Requisitos
- Python 3.10+
- Windows 10/11, Linux o macOS

## Windows (PowerShell)
1. Extraé el ZIP en una carpeta.
2. Abrí PowerShell en esa carpeta.
3. Ejecutá:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   if (-not $env:DB_ENCRYPTION_KEY) {
     $key = (& python -c "import secrets; print(secrets.token_hex(32))").Trim()
     [Environment]::SetEnvironmentVariable("DB_ENCRYPTION_KEY", $key, "User")
     $env:DB_ENCRYPTION_KEY = $key
   }
   ```
   Guardá la clave en un gestor de contraseñas y no la pierdas: sin ella la base no se puede abrir. No la publiques ni la agregues a Git.
4. Si ya tenés `casino_demo.sqlite3`, detené la aplicación y cifrala sin modificar el original:
   ```powershell
   python migrate_db.py
   ```
   La migración crea `casino_demo_encrypted.sqlite3`. Conservá el original hasta verificar la base cifrada y luego guardalo en un lugar protegido o eliminá esa copia sin cifrar.
5. Iniciá la aplicación y abrí `http://127.0.0.1:5000/setup`:
   ```powershell
   python app.py
   ```
6. Creá el perfil CEO usando el correo y la contraseña elegidos. Si el CEO ya existía, iniciá con el correo que tenía registrado; desde **Mi cuenta** podés cambiarlo y también actualizar la contraseña.
7. El CEO puede crear administradores y jugadores. Los administradores pueden crear jugadores y solo ven su ID, saldo y estado. Ambos roles pueden cargar o descontar fichas y desactivar perfiles; desactivar quita el acceso, pero conserva el historial.
8. Los jugadores pueden acceder a su saldo y jugar en **Juegos → Ruleta demo**.

## Cómo probar
- El CEO puede crear y gestionar administradores y jugadores, ajustar fichas ficticias y desactivar/reactivar perfiles.
- Los administradores pueden crear y gestionar solo jugadores; en sus listados e historiales solo ven los ID de los jugadores.
- Los jugadores ven su ID, saldo y pueden cambiar nombre visible (una vez cada 30 días) y contraseña.
- La ruleta usa un cilindro europeo de 0 a 36: rojo/negro paga 1:1 neto; el cero verde paga 35:1 neto. La apuesta se debita o acredita al resolverse cada ronda y queda en el historial.
- El panel Juegos es modular para sumar otros títulos en versiones posteriores.

## Despliegue en Vercel
Vercel ejecuta Flask como una función sin almacenamiento local persistente. Conectá una base PostgreSQL desde una integración del Marketplace (por ejemplo, Neon o Supabase); el antiguo producto Vercel Postgres ya no está disponible para proyectos nuevos.

Configurá el directorio raíz del proyecto como `casino_demo_v1_1`. Configurá `DATABASE_URL` o `POSTGRES_URL` con la URL privada que entrega el proveedor y `APP_SECRET` con un secreto aleatorio persistente. En Vercel, agregá esos valores en **Settings → Environment Variables** para los entornos que uses y volvé a desplegar. No configures `DB_ENCRYPTION_KEY` para este modo: las contraseñas siguen guardándose con hash y el cifrado en reposo/TLS depende de la configuración del proveedor PostgreSQL.

Para pasar los datos existentes, detené la aplicación local, configurá temporalmente `DATABASE_URL` o `POSTGRES_URL` y `APP_SECRET` en tu entorno local y ejecutá `python migrate_to_postgres.py`. El proceso copia perfiles, fichas y movimientos sin modificar `casino_demo.sqlite3`, y se detiene si el destino ya tiene usuarios. Después, verificá el despliegue conectado a esa misma base.

## Datos de prueba y base de datos
Si `DATABASE_URL` o `POSTGRES_URL` está configurada, la aplicación usa PostgreSQL y no el disco local de la función. Para desarrollo local sin URL de PostgreSQL, se usa SQLCipher en `casino_demo_encrypted.sqlite3`; esa modalidad requiere `DB_ENCRYPTION_KEY`.

Para SQLite, la clave de cifrado debe mantenerse fuera del repositorio y respaldarse de forma segura: perderla vuelve irrecuperable la base. Para PostgreSQL, protegé la URL de conexión y verificá que el proveedor tenga cifrado en reposo y conexiones TLS. No se incluyen credenciales predeterminadas; el CEO se configura la primera vez.

## Antes de exponer en internet
Esto es una demo de desarrollo, no un despliegue de producción. Antes de publicarla se requiere revisión de seguridad, HTTPS, servidor WSGI de producción, cookies seguras, límites de intentos de acceso, monitoreo, backups, política de privacidad y pruebas. No expongas el servidor de desarrollo Flask directamente a internet. No agregues apuestas con dinero, depósitos, retiros o premios canjeables sin asesoramiento legal y las licencias/autorizaciones aplicables en tu jurisdicción.
