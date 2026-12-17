# Convo — Real-Time Chat API

**A real-time messaging backend built with FastAPI, asynchronous SQLAlchemy, PostgreSQL, WebSockets, and Redis Pub/Sub.**

Convo is a backend application that provides authenticated one-to-one and group messaging, real-time communication, participant management, message history synchronization, and delivery/read receipts.

The project uses an asynchronous architecture with Redis Pub/Sub to distribute WebSocket events across application instances and PostgreSQL for persistent data storage.

---

**Documentation:** [REST API](http://convo-1ro6.onrender.com/docs) |
[WebSocket API](./WEBSOCKET.md)

## Features

### Authentication and User Management
- User registration and login.
- JWT-based authentication.
- Access and refresh tokens.
- Refresh-token rotation and revocation.
- Secure password hashing using Argon2.
- User profile retrieval and updates.
- User search.

### Chat Management
- Create private and group chats.
- Retrieve a user's chats.
- Retrieve individual chat details.
- Add and remove chat participants.
- Leave group conversations.
- Transfer group administrator privileges.
- Role-based participant management.

### Messaging
- Send, retrieve, edit, and delete messages.
- Message ownership and chat membership validation.
- Cursor-based message pagination.
- Fetch older and newer messages using cursors.
- Persistent message storage in PostgreSQL.

### Real-Time Communication
- WebSocket-based messaging.
- Real-time message broadcasting.
- Typing indicators.
- Message delivery receipts.
- Message read receipts.
- Multiple WebSocket connections per user.
- Redis Pub/Sub for cross-instance event distribution.
- Connection management and cleanup.

### Infrastructure and Deployment
- Asynchronous database operations.
- Database migrations with Alembic.
- Redis integration.
- Docker and Docker Compose support.
- Health checks for PostgreSQL and Redis.
- Deployment using Render, Neon, and Upstash.

---

## Tech Stack

| Category | Technology |
|---|---|
| Language | Python 3.12 |
| Backend Framework | FastAPI |
| ORM | SQLAlchemy 2.0 Async |
| Database | PostgreSQL |
| Database Hosting | Neon |
| Database Migrations | Alembic |
| Validation | Pydantic v2 |
| Authentication | JWT |
| Password Hashing | Argon2 |
| Real-Time Communication | WebSockets |
| Message Distribution | Redis Pub/Sub |
| Redis Hosting | Upstash |
| Package Management | uv |
| Containerization | Docker |
| Deployment | Render |
| Testing | Pytest, HTTPX |

---

## Architecture

Convo follows an asynchronous backend architecture. REST endpoints handle standard API operations, while WebSockets provide persistent connections for real-time communication.

### System Architecture

```mermaid
flowchart TD
    A[Client Applications]

    A -->|REST / HTTP| B[FastAPI Backend]
    A <-->|WebSocket| B

    B --> C[Authentication and Authorization]

    C --> D[REST API Routers]
    C --> E[WebSocket Handler]

    D --> F[Async SQLAlchemy]
    E --> F

    F <--> G[(PostgreSQL / Neon)]

    E --> H[Redis Publisher]
    H --> I[Redis Pub/Sub]
    I --> J[Redis Subscriber]
    J --> K[Connection Manager]

    K --> L[Connected WebSocket Clients]
```

### Real-Time Message Flow

1. A user establishes a WebSocket connection to a particular chat.
2. FastAPI validates the JWT access token.
3. The server verifies that the user belongs to the requested chat.
4. The user sends a message through the WebSocket.
5. The backend persists the message and creates delivery receipts in PostgreSQL.
6. After successful persistence, the backend publishes the message event to Redis.
7. Redis Pub/Sub distributes the event to subscribed application instances.
8. Each instance forwards the event to its locally connected WebSocket clients.

### Why Redis Pub/Sub?

A WebSocket connection exists inside the application instance that accepted it.

If two users connect to different application instances, a local in-memory connection manager cannot communicate with both clients directly.

Redis Pub/Sub solves this by distributing events between instances. Each instance receives the published event and forwards it to its own connected clients.

---

## Project Structure

```text
convo/
│
├── app/
│   ├── main.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   ├── redis.py
│   │   └── pubsub.py
│   │
│   ├── database/
│   │   ├── base.py
│   │   └── connection.py
│   │
│   ├── models/
│   │   ├── user.py
│   │   ├── chat.py
│   │   ├── chat_participant.py
│   │   ├── message.py
│   │   └── message_receipt.py
│   │
│   ├── schemas/
│   │
│   ├── routers/
│   │   ├── auth.py
│   │   ├── users.py
│   │   ├── chats.py
│   │   └── messages.py
│   │
│   └── websocket/
│       ├── auth.py
│       ├── manager.py
│       ├── broadcaster.py
│       └── routes.py
│
├── tests/
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_users.py
│   ├── test_chats.py
│   ├── test_messages.py
│   └── test_websocket.py
│
├── alembic/
├── Dockerfile
├── compose.yaml
├── .dockerignore
├── .env.example
├── .gitignore
├── alembic.ini
├── pyproject.toml
├── uv.lock
├── README.md
└── WEBSOCKET.md
```

*Adjust the structure above if your actual repository has additional or differently named files.*

---

## Getting Started

### Prerequisites

Make sure you have installed:

- Python 3.12+
- PostgreSQL or a Neon PostgreSQL database
- Redis
- Git
- uv package manager
- Docker Desktop (optional, for containerized development)

### 1. Clone the repository

```bash
git clone https://github.com/rishibisht1234/Convo.git
cd convo
```

### 2. Install dependencies

Install project dependencies using uv:

```bash
uv sync
```

### 3. Configure environment variables

Create a `.env` file in the project root.

```env
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/DATABASE?sslmode=require
DIRECT_URL=postgresql+psycopg://USER:PASSWORD@DIRECT_HOST/DATABASE?sslmode=require

SECRET_KEY=your_secure_secret_key
ALGORITHM=HS256

ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

REDIS_URL=redis://localhost:6379/0
```

For a hosted Redis service that requires TLS, use its `rediss://` connection URL instead.

### Environment Variables

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection URL used by the application |
| `DIRECT_URL` | Direct PostgreSQL connection URL for database operations such as migrations |
| `SECRET_KEY` | Secret used for JWT signing and verification |
| `ALGORITHM` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh-token lifetime |
| `REDIS_URL` | Redis connection URL |

**Security:** Never commit your actual `.env` file. Keep it in `.gitignore` and commit only `.env.example` with placeholder values.

### 4. Run database migrations

Apply the Alembic migrations:

```bash
uv run alembic upgrade head
```

### 5. Start Redis

If Redis is installed locally, start your Redis server.

Alternatively, run Redis using Docker:

```bash
docker run -d \
  --name convo-redis \
  -p 6379:6379 \
  redis:7-alpine
```

Verify the connection:

```bash
docker exec -it convo-redis redis-cli ping
```

Expected output:

```text
PONG
```

### 6. Start the FastAPI application

```bash
uv run uvicorn app.main:app --reload
```

The backend will be available at:

| Resource | URL |
|---|---|
| API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |
| Health Check | http://localhost:8000/health |
| Database Health | http://localhost:8000/health/db |

---

## REST API Reference

The following table summarizes the main API operations.

All protected endpoints require a valid JWT access token.

### Authentication

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register` | Register a new user |
| POST | `/auth/login` | Authenticate and obtain tokens |
| POST | Refresh-token route | Obtain a new access token using a refresh token |
| POST | Logout route | Revoke a refresh-token session |

Registration accepts JSON:

```json
{
  "username": "rishi",
  "email": "rishi@example.com",
  "password": "strongpassword123"
}
```

Login accepts JSON:

```json
{
  "email": "rishi@example.com",
  "password": "strongpassword123"
}
```

The authentication response contains:

```json
{
  "access_token": "ACCESS_TOKEN",
  "refresh_token": "REFRESH_TOKEN",
  "token_type": "bearer"
}
```

### User Management

| Method | Endpoint | Description |
|---|---|---|
| GET | `/users/me` | Retrieve the authenticated user's profile |
| PATCH | `/users/me` | Update the authenticated user's profile |
| GET | `/users/search?q={query}` | Search for users |

### Chat Management

| Method | Endpoint | Description |
|---|---|---|
| POST | `/chats` | Create a private or group chat |
| GET | `/chats` | Retrieve the authenticated user's chats |
| GET | `/chats/{chat_id}` | Retrieve chat details |
| POST | `/chats/{chat_id}/participants` | Add participants |
| DELETE | `/chats/{chat_id}/participants/{user_id}` | Remove a participant |
| DELETE | `/chats/{chat_id}/leave` | Leave a group |
| PATCH | `/chats/{chat_id}/admin` | Transfer group administrator privileges |

### Message Management

| Method | Endpoint | Description |
|---|---|---|
| POST | `/chats/{chat_id}/messages` | Create a message |
| GET | `/chats/{chat_id}/messages` | Retrieve message history |
| PATCH | `/chats/{chat_id}/messages/{message_id}` | Edit a message |
| DELETE | `/chats/{chat_id}/messages/{message_id}` | Delete a message |

### Message Pagination

The message-history endpoint supports cursor-based pagination.

| Parameter | Description |
|---|---|
| `limit` | Maximum number of messages to retrieve |
| `before` | Retrieve messages older than the specified message cursor |
| `after` | Retrieve messages newer than the specified message cursor |

The `before` and `after` parameters cannot be used together.

The response includes:

- `messages`
- `has_more`
- `next_cursor`
- `previous_cursor`

This supports loading older messages and synchronizing newer messages after reconnecting.

### Health Checks

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Welcome endpoint |
| GET | `/health` | Check application dependencies |
| GET | `/health/db` | Check PostgreSQL connectivity |

For exact request and response schemas, refer to the Swagger documentation.

---

## WebSocket API

Convo supports real-time communication through authenticated WebSocket connections.

### Connection Endpoint

```text
/ws/{chat_id}?token={access_token}
```

For local development:

```text
ws://localhost:8000/ws/CHAT_UUID?token=ACCESS_TOKEN
```

For production:

```text
wss://convo-1ro6.onrender.com/ws/CHAT_UUID?token=ACCESS_TOKEN
```

### Supported Events

| Event | Direction | Description |
|---|---|---|
| `send_message` | Client → Server | Send a message |
| `message_sent` | Server → Client | Confirm message persistence |
| `new_message` | Server → Client | Broadcast a newly created message |
| `typing_start` | Client → Server / Server → Client | Notify that a user started typing |
| `typing_stop` | Client → Server / Server → Client | Notify that a user stopped typing |
| `message_delivered` | Client → Server | Acknowledge message delivery |
| `mark_read` | Client → Server | Mark a message as read |
| `message_status` | Server → Client | Notify the sender about delivery or read status |
| `error` | Server → Client | Report an event or processing error |

### Example: Send Message

```json
{
  "event": "send_message",
  "data": {
    "content": "Hello from Convo!"
  }
}
```

### Example: Typing Indicator

```json
{
  "event": "typing_start"
}
```

### Example: Delivery Acknowledgement

```json
{
  "event": "message_delivered",
  "data": {
    "message_id": "MESSAGE_UUID"
  }
}
```

### Example: Read Receipt

```json
{
  "event": "mark_read",
  "data": {
    "message_id": "MESSAGE_UUID"
  }
}
```

**Detailed documentation:** See [WEBSOCKET.md](./WEBSOCKET.md) for connection instructions, authentication, event payloads, server responses, error handling, message status lifecycle, and a JavaScript client example.

---

## Database Design

Convo uses PostgreSQL to persist users, chats, participants, messages, and message receipts.

### Main Models

| Model | Responsibility |
|---|---|
| User | Stores user account information |
| Chat | Represents private and group conversations |
| ChatParticipant | Connects users to chats and stores participant roles |
| Message | Stores messages sent within chats |
| MessageReceipt | Tracks delivery and read timestamps for recipients |

### Message Receipt Lifecycle

```text
Message Created
      |
      v
    Pending
      |
      v
   Delivered
      |
      v
     Read
```

The `MessageReceipt` model stores:

- `message_id`
- `recipient_id`
- `delivered_at`
- `read_at`
- `created_at`

Reading a message also implies delivery. Delivery and read timestamps are not overwritten once set.

---

## Docker

Convo supports containerized development using Docker Compose.

### Build and Start

```bash
docker compose up --build
```

The Compose configuration starts:

- FastAPI application
- Redis

PostgreSQL can be provided through the configured Neon database URL.

The API will be accessible at:

```text
http://localhost:8000
```

### Run in Detached Mode

```bash
docker compose up --build -d
```

### View Logs

```bash
docker compose logs -f api
```

### Check Container Status

```bash
docker compose ps
```

### Stop Containers

```bash
docker compose down
```

Redis data is stored in a Docker volume so it can persist across container restarts.

---

## Testing

Convo uses Pytest for API and WebSocket testing.

### Run the complete test suite

```bash
uv run pytest -v
```

### Run individual test modules

```bash
uv run pytest tests/test_auth.py -v
uv run pytest tests/test_users.py -v
uv run pytest tests/test_chats.py -v
uv run pytest tests/test_messages.py -v
uv run pytest tests/test_websocket.py -v
```

The tests use a separate PostgreSQL test database. Configure the test database independently from your development and production databases.

---

## Deployment

Convo is deployed using the following infrastructure:

| Component | Platform |
|---|---|
| Backend | Render |
| Database | Neon PostgreSQL |
| Redis | Upstash |
| Containerization | Docker |

### Deployment Overview

1. Push the application code to GitHub.
2. Create a Docker-based Web Service on Render.
3. Configure the production environment variables.
4. Connect the application to Neon PostgreSQL.
5. Configure the Upstash Redis connection URL.
6. Configure the application health-check path as `/health`.
7. Deploy the application.

### Production Configuration

Use the following environment variables in Render:

```env
DATABASE_URL=YOUR_NEON_DATABASE_URL
DIRECT_URL=YOUR_NEON_DIRECT_DATABASE_URL

SECRET_KEY=YOUR_PRODUCTION_SECRET
ALGORITHM=HS256

ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

REDIS_URL=YOUR_UPSTASH_REDIS_URL
```

Use the `rediss://` scheme for TLS-enabled Upstash connections.

### Production Considerations

- Use HTTPS and secure WebSocket connections (`wss://`).
- Use separate development and production secrets.
- Restrict CORS to trusted frontend origins.
- Validate WebSocket origins separately.
- Keep database and Redis credentials out of source control.
- Use a suitable persistent database.
- Consider the impact of multiple Uvicorn workers on Redis listeners and connection management.

---

## Security

Security measures implemented in Convo include:

- JWT-based authentication.
- Argon2 password hashing.
- Refresh-token storage and revocation.
- Chat membership verification.
- Message ownership validation.
- Participant role checks.
- Validation of incoming WebSocket events.
- Environment-based secret management.

CORS is configured to allow trusted frontend origins. It is not a replacement for authentication or authorization.

---

## Future Improvements

Potential areas for further development:

- WebSocket heartbeat and connection monitoring.
- Automatic reconnection and client-side message synchronization.
- WebSocket rate limiting.
- File and media sharing.
- Push notifications.
- Online/offline presence.
- Group message status aggregation.
- CI/CD with GitHub Actions.
- Additional integration and load testing.
- Frontend application.

---

## Author

**Rishi Bisht**

B.Tech — Computer Science and Engineering (AI & ML)

- [GitHub](https://github.com/rishibisht1234)
- [LinkedIn](https://www.linkedin.com/in/rishi-bisht-476383360/)

---

## Acknowledgements

Built as a backend engineering project to explore asynchronous Python development, real-time communication, database design, authentication, and distributed event handling.

**Convo — Connecting people through real-time communication.**