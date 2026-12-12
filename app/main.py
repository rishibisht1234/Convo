from fastapi import FastAPI

app = FastAPI(
    title = 'Convo API',
    description = 'Real-time messaging API built with FastAPI',
    version = "1.0.0"
)

@app.get('/')
async def root():
    return {
        'message': 'welcome to Convo',
        'status': 'running'
    }