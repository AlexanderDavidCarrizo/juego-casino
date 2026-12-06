# Etapa 4: solicitudes de carga y retiro

Los jugadores pueden enviar solicitudes de carga o retiro y consultar sus estados. El administrador asignado o el CEO puede aprobar, rechazar y completar solicitudes; cada operación valida el alcance en el servidor.

- Las cargas empiezan pendientes. Aprobarlas no acredita fichas; solo la transición a completada crea el crédito.
- Los retiros reservan las fichas disponibles al solicitarse. La reserva impide apostarlas.
- Al completar un retiro, la reserva se consume. Rechazar o cancelar un retiro libera la reserva y devuelve las fichas al saldo disponible.
- Los identificadores de solicitud hacen idempotente el reenvío del mismo formulario.
- Las gestiones externas siguen fuera del casino: no se integra ningún procesador de pagos.

