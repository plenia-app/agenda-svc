import logging

from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings


logger = logging.getLogger(__name__)


class Database:
    client: AsyncIOMotorClient = None
    db = None
    stand_client: AsyncIOMotorClient = None
    stand_db = None


db_instance = Database()


async def connect_to_mongo():
    logger.info(f"Connecting to MongoDB at {settings.mongodb_url.split('@')[-1]}...")
    db_instance.client = AsyncIOMotorClient(settings.mongodb_url)
    await db_instance.client.admin.command("ping")
    db_instance.db = db_instance.client[settings.database_name]
    logger.info("Connected to MongoDB successfully.")

    if settings.stand_mongodb_url:
        logger.info(f"Connecting to stand MongoDB at {settings.stand_mongodb_url.split('@')[-1]}...")
        db_instance.stand_client = AsyncIOMotorClient(settings.stand_mongodb_url)
        await db_instance.stand_client.admin.command("ping")
        stand_database_name = settings.stand_database_name or settings.database_name
        db_instance.stand_db = db_instance.stand_client[stand_database_name]
        logger.info("Connected to stand MongoDB successfully.")


async def close_mongo_connection():
    if db_instance.client:
        db_instance.client.close()
        logger.info("MongoDB connection closed.")
    if db_instance.stand_client:
        db_instance.stand_client.close()
        logger.info("Stand MongoDB connection closed.")


def get_collection(name: str):
    if db_instance.db is None:
        raise RuntimeError("Database not initialized. Call connect_to_mongo() first.")
    return db_instance.db[name]


def get_stand_collection(name: str):
    if db_instance.stand_db is not None:
        return db_instance.stand_db[name]
    return get_collection(name)
