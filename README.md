# Chess MVP Backend

Production-oriented MVP backend for an online chess platform with local Elo rating.

## Stack
- FastAPI + Uvicorn
- PostgreSQL + SQLAlchemy 2.0 (async)
- JWT auth (PyJWT + passlib bcrypt)
- WebSocket realtime via in-process `ConnectionManager`
- Authoritative move validation with `python-chess`
- Active games in process memory (reset on server restart by design)

## Features
- Register / login / refresh / logout
- User profile and leaderboard
- Create / join / play / resign / abort game
- Draw offer and response
- WebSocket realtime events (`snapshot`, `move.accepted`, `game.ended`)
- Server-side chess clock timers using `asyncio` tasks
- Elo rating recalculation at game finish
- Clubs and tournaments minimal APIs

## Quick Start (Docker)
1. Copy env file:
   - `cp .env.example .env`
   - For local debugging, set `DEBUG=true` in `.env` if needed.
2. Ensure `JWT_SECRET_KEY` in `.env` has at least 32 chars.
3. Run:
   - `docker compose up --build`
   - Note: PostgreSQL port is intentionally not published to host for safer defaults.
4. Open docs:
   - [http://localhost:8000/docs](http://localhost:8000/docs)

## Local Run
1. Create virtual env and install deps:
   - `pip install -r requirements.txt`
2. Start PostgreSQL (local or docker).
3. Configure `.env` with your DB URL and JWT secret.
4. Run:
   - `uvicorn app.main:app --reload`

## API Prefix
- REST: `/api/v1/*`
- WebSocket: `/api/v1/ws/games/{game_id}?token=<access_jwt>`

## WebSocket Client Events
- `ping`
- `game.subscribe`
- `game.unsubscribe`
- `move.make`
- `game.resign`
- `draw.offer`
- `draw.reply`

## WebSocket Server Events
- `auth.ok`
- `game.snapshot`
- `move.accepted`
- `draw.offered`
- `draw.resolved`
- `game.ended`
- `error`

## Project Structure
```text
app/
  main.py
  core/
    config.py
    security.py
    database.py
  db/
    session.py
    models/
      base.py
      user.py
      game.py
      rating.py
      club.py
      tournament.py
  schemas/
    auth.py
    user.py
    rating.py
    game.py
    club.py
    tournament.py
  auth/
    router.py
    service.py
    dependencies.py
  users/
    router.py
    service.py
  games/
    chess_engine.py
    schemas.py
    service.py
    router.py
    websocket.py
  rating/
    router.py
    service.py
  clubs/
    router.py
    service.py
  tournaments/
    router.py
    service.py
  utils/
    pgn_utils.py
  ws_manager.py
```

## MVP Notes
- No Redis/Celery/RabbitMQ used.
- Active game sessions are in-memory and process-local.
- On restart, active runtime sessions reset, while persisted game state remains in PostgreSQL.
