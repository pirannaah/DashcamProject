import os
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv("../.env")

# connexion supabase
url: str = os.getenv("SUPABASE_URL")
key: str = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(url, key)

#test de récupération des données
session_test = "session_1794228810266"
response = supabase.table("fingerprints").select("*").eq("session_id", session_test).execute()
print(response.data)

