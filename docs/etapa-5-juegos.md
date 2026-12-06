# Etapa 5: juegos individuales

## Implementado

- Ruleta europea del 0 al 36 con apuestas a número, color, par/impar, mitad y docena.
- Tragamonedas de tres rodillos. Solo tres símbolos iguales pagan.
- Dados de seis caras con apuestas a menos de 7, exactamente 7 y más de 7.
- Resultados generados en el servidor con `secrets`; el navegador solo envía la apuesta.
- Apuesta, sesión, resultado, premio y movimientos de billetera guardados en una transacción.
- Bloqueo de billetera, saldo disponible no negativo e identificador idempotente por envío.
- Historial privado para cada jugador y resultado detallado de cada partida.
- Límite de apuesta configurable con `MAX_BET_AMOUNT` (por defecto, 100.000 fichas).

## Pagos

Los multiplicadores son pagos brutos, incluido el importe apostado. La ruleta paga 36× al número, 2× al color/paridad/mitad y 3× a la docena. La tragamonedas paga 12×, 10×, 5×, 4×, 3× o 2× según el símbolo triple. Los dados pagan 2× para menos/más de 7 y 5× para exactamente 7.

El 0 de la ruleta no pertenece a rojo, negro, par, impar, mitades ni docenas. Todos los juegos usan fichas ficticias; no procesan pagos ni retiros reales. No hay salas ni partidas multijugador habilitadas.

## Migrar y ejecutar

La migración inicial crea la estructura de sesiones, apuestas y resultados, y carga la configuración de los tres juegos. Con la configuración local preparada:

```powershell
docker compose exec -e PYTHONPATH=/app web python casino_virtual/manage.py migrate
docker compose exec -e PYTHONPATH=/app web python casino_virtual/manage.py test tests.test_games
```

En Docker, las migraciones se ejecutan al iniciar el contenedor web. En Vercel, la base debe ser PostgreSQL externa y las migraciones se ejecutan contra el ambiente elegido antes de aceptar partidas.
