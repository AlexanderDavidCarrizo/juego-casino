# Etapa 6: paneles y diseño

## Panel CEO y administrador

- Resumen por permisos: cantidad de jugadores, administradores (solo CEO), fichas ficticias en circulación (saldo disponible más reservado) y solicitudes pendientes.
- Cuentas y billeteras dentro del alcance del usuario; el administrador solo recibe sus jugadores.
- Libro completo y paginado de movimientos, filtrable por jugador y tipo; el CEO ve todo y cada administrador solo su cartera asignada.
- Movimientos, partidas recientes y actividad por juego, con apuestas y resultado neto de jugadores en fichas.
- Registro completo y paginado de operaciones de juego, con filtros por jugador y juego.
- Acceso al historial de auditoría: CEO ve el registro general y cada administrador ve sus acciones y las de sus jugadores.

## Panel de jugador

- Saldo disponible destacado, fichas reservadas, total apostado, ganado y perdido.
- Accesos a ruleta, tragamonedas, dados, billetera, solicitudes, perfil e historial de partidas.
- Los resultados individuales muestran apuesta, premio y resultado neto.
- La billetera y el historial de partidas se pueden recorrer por páginas.

## Identidad visual

Tema oscuro con dorado, rojo y verde, tarjetas de mesa, rodillos/dados/ruleta animados y layouts adaptables a celular, tablet y escritorio. Las animaciones son decorativas y respetan `prefers-reduced-motion`; no generan ni cambian resultados.

## Uso

- El CEO y el administrador ingresan a `/accounts/` después de iniciar sesión.
- El jugador ingresa a `/accounts/player/` y desde allí abre `/games/`.
- La auditoría está en `/audit/`; resultados e historial quedan en `/games/history/`.
