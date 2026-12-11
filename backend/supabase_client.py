"""
Supabase client factory for the backend.
Reads credentials from environment variables (.env) and creates
a single reusable client using the SERVICE ROLE key.

The service role key bypasses Row Level Security, so all backend
database operations work while the public anon key stays locked out.
This key must NEVER be exposed to the frontend.
"""

import os
from dotenv import load_dotenv
from supabase import create_client, Client

# Load variables from backend/.env into the environment.
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

if (
    not SUPABASE_URL
    or not SUPABASE_SERVICE_ROLE_KEY
    or SUPABASE_SERVICE_ROLE_KEY.startswith("your-")
):
    raise RuntimeError(
        "Missing Supabase credentials. Set SUPABASE_URL and "
        "SUPABASE_SERVICE_ROLE_KEY in backend/.env when running locally, "
        "or in your host's environment settings when deployed."
    )

# Single shared client instance for the whole backend.
supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)