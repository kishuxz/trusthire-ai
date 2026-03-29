import os
from dotenv import load_dotenv
load_dotenv()

from utils.qdrant_helpers import delete_user_chunks
from database import get_supabase_admin


def resync_user(user_id: str):
    supabase = get_supabase_admin()
    
    # Delete from Qdrant
    print(f"[resync] deleting Qdrant vectors for user_id={user_id}")
    delete_user_chunks(user_id)
    print(f"[resync] Qdrant vectors deleted")
    
    # Delete from Supabase profile_chunks
    print(f"[resync] deleting Supabase profile_chunks for user_id={user_id}")
    supabase.table("profile_chunks").delete().eq("user_id", user_id).execute()
    print(f"[resync] Supabase chunks deleted")
    
    print(f"[resync] done — now trigger sync via API for user_id={user_id}")


if __name__ == "__main__":
    import sys
    user_id = sys.argv[1] if len(sys.argv) > 1 else "183dcae1-b991-475f-bdef-1ea768182fbe"
    resync_user(user_id)
