# Convo — WebSocket API Documentation

## 1. Overview

Convo provides real-time messaging through WebSockets, allowing connected users to exchange messages, receive typing indicators, and track message delivery and read status.

The WebSocket implementation uses:

- **FastAPI WebSockets** — persistent, bidirectional communication.
- **Redis Pub/Sub** — distributes events across application instances.
- **PostgreSQL** — persists messages and message receipts.
- **JWT authentication** — authenticates connecting users.
- **Chat membership validation** — ensures users can only access chats they belong to.

## 2. Connection

### Endpoint

```text
/ws/{chat_id}?token={access_token}
```

### Production URL

```text
wss://YOUR-RENDER-DOMAIN/ws/{chat_id}?token={access_token}
```

Use `wss://` for secure production connections and `ws://` for local development.

### Connection parameters

| Parameter | Type | Required | Description |
|---|---|---|---|
| chat_id | UUID | Yes | ID of the chat to connect to |
| token | JWT | Yes | Valid access token |

### Example

```javascript
const socket = new WebSocket(
  `wss://YOUR-RENDER-DOMAIN/ws/${chatId}?token=${accessToken}`
);
```

### Authentication and authorization

When a connection is established, the server:

1. Extracts the JWT access token.
2. Validates its signature and expiration.
3. Retrieves the authenticated user.
4. Checks whether the user belongs to the requested chat.
5. Accepts the WebSocket connection if authorized.
6. Registers the connection with the ConnectionManager.

Connections are rejected if the token is invalid, expired, or the user is not a participant in the chat.

**Important:** Never share access tokens or expose them in application logs.

## 3. Event structure

All incoming WebSocket events use JSON.

The general event structure is:

```json
{
  "event": "event_name",
  "data": {}
}
```

Some events, such as typing indicators, do not require a `data` object from the client.

## 4. Client-to-server events

### 4.1 Send Message

Sends a message to the current chat.

**Event:** `send_message`

**Payload:**

```json
{
  "event": "send_message",
  "data": {
    "content": "Hello! How are you?"
  }
}
```

**Server behavior:**

1. Validates the event.
2. Creates a new message in PostgreSQL.
3. Creates pending delivery receipts for the other chat participants.
4. Commits the transaction.
5. Sends an acknowledgement to the sender.
6. Publishes the new message through Redis.

**Sender acknowledgement:**

```json
{
  "event": "message_sent",
  "data": {
    "message_id": "MESSAGE_UUID",
    "chat_id": "CHAT_UUID"
  }
}
```

**Broadcast event:**

```json
{
  "event": "new_message",
  "data": {
    "id": "MESSAGE_UUID",
    "chat_id": "CHAT_UUID",
    "sender_id": "USER_UUID",
    "username": "rishi",
    "content": "Hello! How are you?",
    "created_at": "2026-12-17T12:30:00+00:00"
  }
}
```

The message is broadcast to connected clients in the chat.

### 4.2 Typing Start

Notifies other chat participants that a user has started typing.

**Event:** `typing_start`

**Payload:**

```json
{
  "event": "typing_start"
}
```

**Broadcast response:**

```json
{
  "event": "typing_start",
  "data": {
    "user_id": "USER_UUID",
    "username": "rishi"
  }
}
```

The sender's own connections are excluded from this broadcast.

### 4.3 Typing Stop

Notifies other chat participants that a user has stopped typing.

**Event:** `typing_stop`

**Payload:**

```json
{
  "event": "typing_stop"
}
```

**Broadcast response:**

```json
{
  "event": "typing_stop",
  "data": {
    "user_id": "USER_UUID",
    "username": "rishi"
  }
}
```

### 4.4 Message Delivered

Notifies the server that a recipient has received a message.

**Event:** `message_delivered`

**Payload:**

```json
{
  "event": "message_delivered",
  "data": {
    "message_id": "MESSAGE_UUID"
  }
}
```

**Server behavior:**

1. Finds the message in the specified chat.
2. Verifies that the current user is not the sender.
3. Finds the recipient's message receipt.
4. Updates `delivered_at` if it has not already been set.
5. Notifies the original sender.

**Sender notification:**

```json
{
  "event": "message_status",
  "data": {
    "message_id": "MESSAGE_UUID",
    "recipient_id": "RECIPIENT_UUID",
    "status": "delivered",
    "delivered_at": "2026-12-17T12:30:10+00:00"
  }
}
```

### 4.5 Mark Message as Read

Notifies the server that a recipient has read a message.

**Event:** `mark_read`

**Payload:**

```json
{
  "event": "mark_read",
  "data": {
    "message_id": "MESSAGE_UUID"
  }
}
```

**Server behavior:**

1. Finds the message in the specified chat.
2. Verifies that the current user is not the sender.
3. Finds the recipient's message receipt.
4. Updates `read_at` if it has not already been set.
5. Sets `delivered_at` if it was previously empty.
6. Notifies the original sender.

**Sender notification:**

```json
{
  "event": "message_status",
  "data": {
    "message_id": "MESSAGE_UUID",
    "recipient_id": "RECIPIENT_UUID",
    "status": "read",
    "read_at": "2026-12-17T12:31:00+00:00"
  }
}
```

Reading a message automatically implies delivery.

## 5. Server-to-client events

| Event | Description | Recipient |
|---|---|---|
| `message_sent` | Confirms successful message persistence | Sender |
| `new_message` | Announces a newly created message | Connected chat clients |
| `typing_start` | User started typing | Other connected chat users |
| `typing_stop` | User stopped typing | Other connected chat users |
| `message_status` | Reports delivery or read status | Original sender |
| `error` | Reports invalid input or processing errors | Requesting client |

## 6. Error handling

The server can send error events in this format:

```json
{
  "event": "error",
  "detail": "Invalid event format"
}
```

Possible errors include:

| Error | Meaning |
|---|---|
| Invalid JSON | Incoming data is not valid JSON |
| Invalid event format | Event does not match the expected schema |
| Could not save message | Message persistence failed |
| Message not found | Message does not exist in the requested chat |
| You cannot acknowledge your own message | Sender attempted to acknowledge their own message |
| Delivery receipt not found | No matching recipient receipt exists |
| Read receipt not found | No matching recipient receipt exists |

Invalid or expired tokens and unauthorized chat membership cause connection rejection rather than an ordinary event response.

## 7. Message status lifecycle

A message receipt tracks the recipient's delivery and read timestamps.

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

| Status | Database field | Meaning |
|---|---|---|
| Pending | Both timestamps NULL | Message has been created but no delivery acknowledgement has been recorded |
| Delivered | `delivered_at` | Recipient has acknowledged delivery |
| Read | `read_at` | Recipient has acknowledged reading |

Reading a message also sets its delivery timestamp if it was not already set.

## 8. Redis Pub/Sub architecture

Convo uses Redis Pub/Sub to distribute WebSocket events across application instances.

### Message flow

```text
Client A
   |
   v
FastAPI WebSocket
   |
   v
Validate Event
   |
   v
PostgreSQL
   |
   v
Redis Publisher
   |
   v
Redis Channel: chat:{chat_id}
   |
   v
Redis Subscriber
   |
   v
ConnectionManager
   |
   v
Connected WebSocket Clients
```

Each application instance subscribes to chat channels and forwards received events to its locally connected WebSocket clients.

This allows users connected to different application instances to communicate through Redis.

## 9. Connection lifecycle

1. Client establishes a WebSocket connection.
2. Server authenticates the user.
3. Server verifies chat membership.
4. ConnectionManager registers the socket.
5. Client and server exchange events.
6. On disconnection, the server removes the socket from ConnectionManager.

Multiple WebSocket connections for the same user and chat are supported.

## 10. Example JavaScript client

```javascript
const socket = new WebSocket(
  `wss://YOUR-RENDER-DOMAIN/ws/${chatId}?token=${accessToken}`
);

socket.onopen = () => {
  console.log("Connected to Convo");

  socket.send(JSON.stringify({
    event: "send_message",
    data: {
      content: "Hello from Convo!"
    }
  }));
};

socket.onmessage = (event) => {
  const data = JSON.parse(event.data);

  switch (data.event) {
    case "message_sent":
      console.log("Message saved:", data.data.message_id);
      break;

    case "new_message":
      console.log("New message:", data.data);
      break;

    case "message_status":
      console.log("Message status:", data.data);
      break;

    case "typing_start":
      console.log("User is typing:", data.data.username);
      break;

    case "typing_stop":
      console.log("User stopped typing:", data.data.username);
      break;

    case "error":
      console.error("WebSocket error:", data.detail);
      break;
  }
};

socket.onclose = () => {
  console.log("Disconnected from Convo");
};

socket.onerror = (error) => {
  console.error("WebSocket connection error:", error);
};
```

## 11. Important implementation notes

- WebSocket connections require a valid access token.
- Users must be members of the requested chat.
- Message persistence happens before broadcasting.
- Redis distributes events between application instances.
- Delivery and read receipts are stored in PostgreSQL.
- Delivery and read timestamps are only set once.
- Reading a message implies delivery.
- Clients should reconnect after unexpected disconnections and use the REST message-history endpoint to synchronize missed messages.

---

**Project:** Convo — Real-Time Chat API  
**Technology:** FastAPI, SQLAlchemy Async, PostgreSQL, Redis Pub/Sub, WebSockets, JWT  
**WebSocket endpoint:** `/ws/{chat_id}`