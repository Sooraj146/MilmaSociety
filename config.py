import os
from pymongo import MongoClient

class Config:
    MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/")
    DATABASE_NAME = "milk_society_db"
    SECRET_KEY = os.environ.get("SECRET_KEY", "your-secret-key-here")

def get_db():
    client = MongoClient(Config.MONGO_URI)
    return client[Config.DATABASE_NAME]
