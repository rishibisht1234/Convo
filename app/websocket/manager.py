
from fastapi import WebSocket


class ConnectionManager:

    def __init__(self):
        self.active_connections: dict[
            str, dict[str, list[WebSocket]]
        ] = {}

    async def connect(
        self,
        chat_id: str,
        user_id: str,
        websocket: WebSocket
    ):
        await websocket.accept()

        self.active_connections.setdefault(chat_id, {})
        self.active_connections[chat_id].setdefault(user_id, [])

        self.active_connections[chat_id][user_id].append(websocket)

    def disconnect(
        self,
        chat_id: str,
        user_id: str,
        websocket: WebSocket
    ):
        if chat_id not in self.active_connections:
            return

        user_connections = self.active_connections[chat_id].get(user_id)

        if user_connections and websocket in user_connections:
            user_connections.remove(websocket)

        if user_connections == []:
            del self.active_connections[chat_id][user_id]

        if not self.active_connections[chat_id]:
            del self.active_connections[chat_id]

    
    async def broadcast(self, chat_id: str, message: dict, exclude_user_id: str|None = None):
        chat_connections = self.active_connections.get(chat_id, {})

        for user_id, user_connections in list(chat_connections.items()):
            if user_id == exclude_user_id:
                continue
            for websocket in user_connections.copy():
                try:
                    await websocket.send_json(message)
                except Exception:
                    self.disconnect(chat_id, user_id, websocket)

    

    async def send_personal_message(
        self,
        chat_id: str,
        user_id: str,
        message: dict
    ):
        user_connections = self.active_connections.get(
            chat_id, {}
        ).get(user_id, [])

        for websocket in user_connections.copy():
            await websocket.send_json(message)



    async def broadcast_local(
    self,
    chat_id: str,
    message: dict,
    exclude_user_id: str | None = None,
    ):
        chat_connections = self.active_connections.get(chat_id, {})

        for user_id, connections in list(chat_connections.items()):
            if user_id == exclude_user_id:
                continue

            for websocket in list(connections):
                try:
                    await websocket.send_json(message)
                except Exception:
                    self.disconnect(chat_id, user_id, websocket)