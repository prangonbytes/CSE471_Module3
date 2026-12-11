import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', 'default-dev-secret-key-cse471')
    MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017/vayelle_db')
    DB_NAME = os.getenv('DB_NAME', 'vayelle_db')
    DEBUG = os.getenv('FLASK_DEBUG', '1') == '1'
    MAX_CONTENT_LENGTH = 100 * 1024 * 1024  # GLB model, product image, and six generated previews
    
    # Cloudinary API Configuration (Athoy Roy — Module 1)
    CLOUDINARY_CLOUD_NAME = os.getenv('CLOUDINARY_CLOUD_NAME', '')
    CLOUDINARY_API_KEY = os.getenv('CLOUDINARY_API_KEY', '')
    CLOUDINARY_API_SECRET = os.getenv('CLOUDINARY_API_SECRET', '')

    # SSLCommerz Sandbox Configuration (Module 2)
    SSLCOMMERZ_STORE_ID = os.getenv('SSLCOMMERZ_STORE_ID', '').strip()
    SSLCOMMERZ_STORE_PASS = os.getenv('SSLCOMMERZ_STORE_PASS', '').strip()
    SSLCOMMERZ_ENVIRONMENT = 'sandbox'
    SSLCOMMERZ_IS_SANDBOX = True

    # Gemini AI Configuration
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '').strip()
    GEMINI_IMAGE_MODEL = os.getenv('GEMINI_IMAGE_MODEL', 'gemini-2.5-flash-image').strip()

    # Cloudflare Workers AI Configuration (Workers Free tier only)
    CLOUDFLARE_ACCOUNT_ID = os.getenv('CLOUDFLARE_ACCOUNT_ID', '').strip()
    CLOUDFLARE_API_TOKEN = os.getenv('CLOUDFLARE_API_TOKEN', '').strip()
    CLOUDFLARE_AI_IMAGE_MODEL = '@cf/black-forest-labs/flux-2-klein-4b'
    
    # Session cookie security settings
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    PERMANENT_SESSION_LIFETIME = 86400  # 24 hours in seconds
