
from fastapi import FastAPI, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.database.connection import get_db
from app.routers import auth, users, chats, messages

app = FastAPI(
    title="Convo API",
    description="Real-time messaging API",
    version="1.0.0"
)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(chats.router)
app.include_router(messages.router)

@app.get("/")
async def root():
    return {"message": "Welcome to Convo!"}


@app.get("/health/db")
async def database_health(
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(text("SELECT 1"))

    return {
        "database": "connected",
        "result": result.scalar()
    }
