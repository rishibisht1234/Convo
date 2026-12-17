
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import redis_client, close_redis
from app.database.connection import get_db, engine
from app.routers import auth, users, chats, messages
from app.websocket.routes import router as websocket_router
from app.websocket.routes import redis_listener
from fastapi.middleware.cors import CORSMiddleware

@asynccontextmanager
async def lifespan(app: FastAPI):
    await redis_client.ping()
    print("Redis connected successfully")

    listener_task = asyncio.create_task(redis_listener())

    try:
        yield

    finally:
        listener_task.cancel()

        await asyncio.gather(
            listener_task,
            return_exceptions=True
        )

        await close_redis()
        await engine.dispose()

        print("Application resources closed")



app = FastAPI(
    lifespan=lifespan,
    title="Convo API",
    description="Real-time messaging API",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5173",
        "https://your-frontend-domain.com",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(chats.router)
app.include_router(messages.router)
app.include_router(websocket_router)


@app.get("/")
async def root():
    return {"message": "Welcome to Convo!"}


@app.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    health = {
        "status": "healthy",
        "services": {
            "database": "connected",
            "redis": "connected",
        },
    }
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        health["services"]["database"] = "disconnected"
        health["status"] = "unhealthy"

    try:
        await redis_client.ping()
    except Exception:
        health["services"]["redis"] = "disconnected"
        health["status"] = "unhealthy"

    if health['status'] == 'unhealthy':
        raise HTTPException(status_code=503, detail=health) 
    return health