import logging
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from config import Config

logger = logging.getLogger(__name__)

_client = None
_db = None

def get_db_client():
    """Initializes and caches the MongoDB client."""
    global _client
    if _client is None:
        try:
            kwargs = {'serverSelectionTimeoutMS': 5000}
            uri = Config.MONGO_URI
            if 'mongodb+srv://' in uri or 'ssl=true' in uri.lower() or 'tls=true' in uri.lower():
                try:
                    import certifi
                    kwargs['tlsCAFile'] = certifi.where()
                except ImportError:
                    pass
            _client = MongoClient(uri, **kwargs)
        except Exception as e:
            logger.error(f"Error creating MongoClient: {e}")
            return None
    return _client

def get_db():
    """Returns the database instance."""
    global _db
    if _db is None:
        client = get_db_client()
        if client is not None:
            _db = client[Config.DB_NAME]
            # Ensure unique index on email
            try:
                _db.users.create_index("email", unique=True)
                _db.shoes.create_index("created_at")
            except Exception as e:
                logger.warning(f"Could not initialize indexes: {e}")
    return _db

def check_db_connection():
    """Checks whether the database connection is alive and reachable.
    Returns (True, 'Connected') or (False, error_message).
    """
    try:
        client = get_db_client()
        if client is None:
            return False, "MongoClient initialization failed."
        # Ping the server
        client.admin.command('ping')
        return True, "MongoDB connected successfully."
    except (ConnectionFailure, ServerSelectionTimeoutError) as e:
        return False, f"Could not connect to MongoDB: {str(e)}"
    except Exception as e:
        return False, f"Database error: {str(e)}"

def get_users_collection():
    db = get_db()
    return db.users if db is not None else None

def get_shoes_collection():
    db = get_db()
    return db.shoes if db is not None else None

def get_palettes_collection():
    """Returns the palettes collection for storing user-created and saved palettes."""
    db = get_db()
    if db is not None:
        try:
            db.palettes.create_index("created_at")
        except Exception as e:
            logger.warning(f"Could not initialize palettes index: {e}")
        return db.palettes
    return None

def get_saved_designs_collection():
    """Returns the saved_designs collection for storing customized shoe design states."""
    db = get_db()
    if db is not None:
        try:
            db.saved_designs.create_index("created_at")
            db.saved_designs.create_index([("user_id", 1), ("created_at", -1)])
        except Exception as e:
            logger.warning(f"Could not initialize saved_designs index: {e}")
        return db.saved_designs
    return None

def get_gallery_collection():
    """Returns the community gallery posts collection."""
    db = get_db()
    if db is not None:
        try:
            db.gallery_posts.create_index("created_at")
            db.gallery_posts.create_index("likes_count")
            db.gallery_posts.create_index("is_public")
        except Exception as e:
            logger.warning(f"Could not initialize gallery_posts index: {e}")
        return db.gallery_posts
    return None

def get_orders_collection():
    """Returns the orders collection for tracking user checkout purchases."""
    db = get_db()
    if db is not None:
        try:
            db.orders.create_index("tran_id", unique=True)
            db.orders.create_index([("user_id", 1), ("created_at", -1)])
        except Exception as e:
            logger.warning(f"Could not initialize orders index: {e}")
        return db.orders
    return None

def get_outfit_analyses_collection():
    """Returns the outfit_analyses collection for storing AI & fallback styling results."""
    db = get_db()
    if db is not None:
        try:
            db.outfit_analyses.create_index("created_at")
        except Exception as e:
            logger.warning(f"Could not initialize outfit_analyses index: {e}")
        return db.outfit_analyses
    return None

def get_materials_collection():
    """Returns the materials collection for customized shoe uppers."""
    db = get_db()
    return db.materials if db is not None else None

def get_soles_collection():
    """Returns the soles collection for custom footwear platform soles."""
    db = get_db()
    return db.soles if db is not None else None

def get_design_assets_collection():
    """Returns the design_assets collection for decorative badges, logos & stripes."""
    db = get_db()
    return db.design_assets if db is not None else None


