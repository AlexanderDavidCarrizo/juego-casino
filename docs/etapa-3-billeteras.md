# Etapa 3: billeteras y movimientos

Cada jugador tiene una billetera con saldo disponible, saldo reservado y contadores acumulados. Las cuentas de jugador nuevas reciben una billetera al crearse; la migración también crea billeteras en cero para jugadores preexistentes. No se asignan fichas iniciales automáticamente.

El CEO o el administrador asignado puede cargar o descontar fichas desde el detalle de la billetera. La operación valida rol, alcance, importe positivo y fondos disponibles; bloquea la fila de la billetera dentro de una transacción y guarda saldo anterior, saldo posterior, actor, motivo, fecha e identificador idempotente.

El historial no tiene rutas de edición o borrado. El modelo rechaza cambios y la migración PostgreSQL instala un trigger para rechazar también `UPDATE` y `DELETE` directos sobre el libro de movimientos. Las vistas de billetera son de lectura para jugadores y administradores; solo las cargas y descuentos pasan por el servicio transaccional.

Las fichas siguen siendo puntos ficticios, sin valor monetario. No se conectan pagos ni retiros externos en esta etapa.

