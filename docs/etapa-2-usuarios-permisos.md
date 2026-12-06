# Etapa 2: usuarios y permisos

## Alta inicial del CEO

Con los servicios iniciados, creá la única cuenta CEO desde el comando oficial de Django:

```powershell
docker compose exec web python casino_virtual/manage.py createsuperuser
```

El gestor asigna el rol CEO al superusuario y la base impide crear un segundo CEO. No hay registro público: el CEO crea administradores y jugadores desde **Cuentas → Crear cuenta**. Un administrador solo puede crear jugadores.

## Acceso y alcance

- Inicio de sesión: `/accounts/login/`.
- El CEO ve las cuentas y puede modificar o desactivar administradores y jugadores.
- Un administrador solo ve, edita y desactiva jugadores asignados a su cuenta.
- Los jugadores acceden a su perfil; no pueden entrar a la gestión de cuentas.
- Desactivar es una baja lógica: bloquea el inicio de sesión, conserva la fila y registra la fecha de baja.
- El cierre de sesión usa una solicitud POST protegida por CSRF.

Los roles se comprueban en las vistas del servidor y también tienen restricciones en PostgreSQL. Los formularios no permiten asignar el rol CEO ni elevar privilegios.

CEO y administradores deben configurar una app autenticadora TOTP en su primer acceso, antes de entrar al panel. Pueden generar códigos de respaldo desde **Mi perfil → Seguridad en dos pasos** y guardarlos fuera de su dispositivo principal. Los jugadores pueden activar el segundo factor opcionalmente.

## Verificación

```powershell
docker compose exec -e PYTHONPATH=/app web python casino_virtual/manage.py test tests
docker compose exec -e PYTHONPATH=/app web python casino_virtual/manage.py makemigrations --check --dry-run
```

