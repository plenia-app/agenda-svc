import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import close_mongo_connection, connect_to_mongo
from app.routers.organization_events import router as organization_events_router
from app.routers.scheduling import router as scheduling_router
from app.routers.speeches import router as speeches_router
from app.routers.company_requests import router as company_requests_router
from app.routers.workshops import router as workshops_router


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await connect_to_mongo()
    except Exception as e:
        logger.error(f"Error during startup database connection: {e}")
        logger.warning("Application started but database is offline. Endpoints will fail until MongoDB is running.")

    yield

    await close_mongo_connection()


app = FastAPI(
    title="Conference Agenda API",
    description="Organizer API to build and manage the official conference agenda: organization events, speeches, and workshops.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(company_requests_router)
app.include_router(organization_events_router)
app.include_router(scheduling_router)
app.include_router(speeches_router)
app.include_router(workshops_router)


@app.get("/")
async def read_root():
    return {
        "message": "Conference Agenda API is running. Go to /docs for API documentation.",
        "docs": "/docs",
    }
