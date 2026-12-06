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
   python app.py
   ```
4. Abrí `http://127.0.0.1:5000/setup`.
5. Creá tu usuario CEO y una contraseña propia de al menos 12 caracteres.
6. Iniciá sesión. Desde el CEO creá una cuenta de jugador y asignale fichas ficticias.
7. Cerrá sesión y entrá con la cuenta del jugador. Abrí **Juegos → Ruleta demo**.

## Cómo probar
- El CEO puede crear administradores y jugadores, ver todos los perfiles, ajustar fichas ficticias y dar de baja/reactivar cuentas.
- Los administradores pueden crear y gestionar solo jugadores.
- Los jugadores ven su ID, saldo y pueden cambiar nombre visible (una vez cada 30 días) y contraseña.
- La ruleta usa un cilindro europeo de 0 a 36: rojo/negro paga 1:1 neto; el cero verde paga 35:1 neto. La apuesta se debita o acredita al resolverse cada ronda y queda en el historial.
- El panel Juegos es modular para sumar otros títulos en versiones posteriores.

## Datos de prueba y base de datos
La base SQLite `casino_demo.sqlite3` se inicializa automáticamente al cargar la aplicación, tanto con `python app.py` como al usar Flask/WSGI. Por defecto, el archivo queda junto a `app.py`, independientemente de la carpeta desde la que se inicie el servidor. Las cuentas (CEO, administradores y jugadores), sus saldos, los movimientos y las rondas se guardan en esa base y permanecen después de detener o reiniciar la aplicación. SQLite usa registro WAL y confirmaciones durables para recuperarse de una caída del proceso.

Podés definir `DB_PATH` para guardar la base en otra ubicación persistente. Si el servidor se traslada a otra máquina, copiá la base con la aplicación detenida o generá un backup consistente; WAL protege frente a caídas, pero no reemplaza backups ante fallas o pérdida del disco. Para empezar de cero, detené el servidor y borrá el archivo de la base. No se incluyen credenciales predefinidas: el CEO se configura la primera vez.

## Antes de exponer en internet
Esto es una demo de desarrollo, no un despliegue de producción. Antes de publicarla se requiere revisión de seguridad, HTTPS, servidor WSGI de producción, cookies seguras, límites de intentos de acceso, monitoreo, backups, política de privacidad y pruebas. No expongas el servidor de desarrollo Flask directamente a internet. No agregues apuestas con dinero, depósitos, retiros o premios canjeables sin asesoramiento legal y las licencias/autorizaciones aplicables en tu jurisdicción.
