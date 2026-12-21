import os
from dotenv import load_dotenv
from db.postgres import PostgresClient

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

# Keep this name for existing ingestion/retrieval callers. The connection is
# opened only when a query executes, which keeps imports and offline tests safe.
supabase = PostgresClient(DATABASE_URL or "")


def _database() -> PostgresClient:
    return supabase


def upsert_posting(posting: dict) -> dict:
    """
    Takes one cleaned posting and inserts or updates it in the database.
    If source + external_id already exists, it updates that row.
    If it's new, it inserts a new row.
    """
    
    try:
        # Try to update first
        response = _database().table("job_postings").update(posting).eq("source", posting["source"]).eq("external_id", posting["external_id"]).execute()
        
        # If no rows were updated, insert instead
        if not response.data:
            response = _database().table("job_postings").insert(posting).execute()
        
        return response.data[0] if response.data else None
    except Exception as e:
        print(f"Error upserting posting {posting.get('external_id')}: {e}")
        return None

def update_posting_seniority(posting_id: int, seniority: str, confidence: float) -> dict:
    """
    Updates a posting with its extracted seniority level.
    """
    response = _database().table("job_postings").update({
        "extracted_seniority": seniority,
        "seniority_confidence": confidence
    }).eq("id", posting_id).execute()
    
    return response.data[0] if response.data else None

def update_posting_skills(posting_id: int, skills: dict) -> dict:
    """
    Updates a posting with extracted skills.
    skills is a dict like {"backend": ["python", "django"], "devops": ["docker"]}
    """
    # Flatten all skills into one list
    all_skills = []
    for category, skill_list in skills.items():
        all_skills.extend(skill_list)
    
    response = _database().table("job_postings").update({
        "extracted_skills": all_skills,
        "skills_categories": str(skills)  # Save as JSON string
    }).eq("id", posting_id).execute()
    
    return response.data[0] if response.data else None

def save_extraction(extraction) -> dict:
    """
    Takes a validated JobExtraction object and saves it to database.
    """
    response = _database().table("job_postings").update({
        "extracted_seniority": extraction.seniority,
        "seniority_confidence": extraction.seniority_confidence,
        "extracted_skills": extraction.skills,
        "skills_categories": str(extraction.skills_by_category)
    }).eq("id", extraction.posting_id).execute()

    return response.data[0] if response.data else None
