# Esquema futuro multijugador (deshabilitado)

El app `multiplayer` contiene las tablas `FutureMatch`, `MatchPlayer` y `MatchBet` para que la base tenga el espacio de extensión pedido en el diseño. No tiene rutas, vistas, formularios, servicios de saldo ni registro en el panel admin. Ningún jugador puede crear una sala o unirse desde la web. Las tablas no se usan en la versión actual.

La próxima etapa tendrá que definir primero la reserva y liquidación atómica de todos los participantes, controles de idempotencia y reglas de empate. Este esquema por sí solo no habilita partidas ni operaciones de fichas.
