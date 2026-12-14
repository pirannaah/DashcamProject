import os
import cv2
import imagehash
from PIL import Image
from dotenv import load_dotenv
from supabase import create_client, Client

# 1. Connexion à Supabase
load_dotenv("../.env")
url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(url, key)


def get_cloud_hashes(session_id: str):
    """Récupère les hashs enregistrés dans Supabase triés par ordre chronologique."""
    response = (
        supabase.table("fingerprints")
        .select("*")
        .eq("session_id", session_id)
        .order("frame_index")
        .execute()
    )
    return response.data


def extract_video_hashes(video_path: str, interval_sec: int = 2):
    """Extrait une frame toutes les `interval_sec` secondes et calcule son dHash."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise FileNotFoundError(f"Impossible d'ouvrir la vidéo : {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if not fps or fps <= 0 or fps > 120:
        fps = 30.0

    frame_step = int(fps * interval_sec)
    local_hashes = []
    frame_count = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        if frame_count % frame_step == 0:
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(rgb_frame)
            dhash_val = str(imagehash.dhash(pil_image))
            local_hashes.append({
                "time_sec": round(frame_count / fps, 1),
                "hash": dhash_val
            })

        frame_count += 1

    cap.release()
    return local_hashes


def verify_video_integrity(cloud_records: list, local_frames: list, threshold_percent: float = 85.0):
    """Compare les hashs Cloud et Locaux via la distance de Hamming."""
    if not cloud_records:
        print("❌ Aucune donnée trouvée dans le Cloud pour cette session.")
        return

    nb_compare = min(len(cloud_records), len(local_frames))
    valid_count = 0

    print(f"--- AUDIT D'INTÉGRITÉ (Seuil de tolérance : {threshold_percent}%) ---")
    if len(cloud_records) != len(local_frames):
        print(f"⚠️ Attention : {len(cloud_records)} hashs Cloud vs {len(local_frames)} frames locales (possible coupure vidéo).")

    for i in range(nb_compare):
        cloud_item = cloud_records[i]
        local_item = local_frames[i]

        h_cloud = imagehash.hex_to_hash(cloud_item["hash_value"])
        h_local = imagehash.hex_to_hash(local_item["hash"])

        # Distance de Hamming (nombre de bits différents sur 64)
        distance = h_cloud - h_local
        similarity = round((1 - (distance / 64.0)) * 100, 1)

        is_ok = similarity >= threshold_percent
        if is_ok:
            valid_count += 1
        status = "Ok" if is_ok else "Alerte fraude!!!!!"

        print(
            f"Frame #{cloud_item['frame_index']} (t={local_item['time_sec']}s) | "
            f"Cloud: {cloud_item['hash_value']} | Local: {local_item['hash']} | "
            f"Similarité: {similarity}% -> {status}"
        )

    global_score = round((valid_count / max(len(cloud_records), len(local_frames))) * 100, 1)
    print(f"\Verdict : {valid_count}/{max(len(cloud_records), len(local_frames))} frames conformes ({global_score}%)")


if __name__ == "__main__":
    SESSION_ID = "session_1796947542174"
    VIDEO_FILE = "test2.webm"

    cloud_data = get_cloud_hashes(SESSION_ID)
    local_data = extract_video_hashes(VIDEO_FILE, interval_sec=2)
    verify_video_integrity(cloud_data, local_data, threshold_percent=85.0)
