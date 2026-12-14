import os
import re
import tempfile
import cv2
import imagehash
import streamlit as st
from PIL import Image
from dotenv import load_dotenv
from supabase import create_client, Client

# --- CONFIGURATION PAGE ---
st.set_page_config(page_title="Assureur - Audit vidéo Dashcam", layout="wide")

# --- CONNEXION SUPABASE ---
load_dotenv("../.env")
url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")

if not url or not key:
    st.error("Variables SUPABASE_URL ou SUPABASE_KEY introuvables dans ../.env")
    st.stop()

supabase: Client = create_client(url, key)


# --- FONCTIONS MÉTIER ---
def get_recent_sessions():
    """Récupère la liste des session_id distincts récents dans Supabase."""
    res = supabase.table("fingerprints").select("session_id, timestamp").order("timestamp", desc=True).limit(100).execute()
    seen = []
    for row in res.data:
        sid = row["session_id"]
        if sid not in seen:
            seen.append(sid)
    return seen


def get_cloud_hashes(session_id: str):
    """Récupère les empreintes Cloud ordonnées pour une session."""
    res = (
        supabase.table("fingerprints")
        .select("*")
        .eq("session_id", session_id)
        .order("frame_index")
        .execute()
    )
    return res.data


def delete_session(session_id: str):
    """Purge les données obsolètes d'une session dans Supabase."""
    supabase.table("fingerprints").delete().eq("session_id", session_id).execute()


def extract_video_hashes(video_path: str, interval_sec: int = 2):
    """Extrait une frame toutes les `interval_sec` secondes et calcule son dHash."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return []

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
                "hash": dhash_val,
                "image": pil_image
            })

        frame_count += 1

    cap.release()
    return local_hashes


# --- INTERFACE UTILISATEUR (ASSUREUR) ---
st.title("Décodeur assureur")
st.markdown("Vérification de l'intégrité de la vidéo dashcam en comparant ses empreintes perceptuelles (`dHash`) avec la trace temps réel du Cloud.")

# Barre latérale : Calibrage et Gestion BDD
with st.sidebar:
    st.header("Calibrage & BDD")
    threshold = st.slider(
        "Seuil de similarité minimale (%)",
        min_value=50,
        max_value=100,
        value=75,
        step=1,
        help="Tolère la compression vidéo tout en bloquant les montages/floutages."
    )
    # interval = st.number_input("Intervalle de capture (sec)", min_value=1, max_value=10, value=2)

    st.divider()
    st.subheader("Maintenance Cloud")
    recent_sessions = get_recent_sessions()
    if recent_sessions:
        session_to_purge = st.selectbox("Sessions en base :", recent_sessions)
        if st.button("Purger cette session"):
            delete_session(session_to_purge)
            st.success(f"Session {session_to_purge} supprimée.")
            st.rerun()
    else:
        st.info("Aucune session enregistrée dans Supabase.")

# Zone principale : Upload vidéo
uploaded_file = st.file_uploader("1. Déposez la vidéo fournie par le conducteur (.webm, .mp4)", type=["webm", "mp4"])

# Détection automatique du session_id depuis le nom du fichier
detected_session = ""
if uploaded_file is not None:
    match = re.search(r"(session_\d+)", uploaded_file.name)
    if match:
        detected_session = match.group(1)

session_id = st.text_input(
    "2. Identifiant de session (détecté automatiquement depuis le nom du fichier)",
    value=detected_session,
    placeholder="ex: session_1794227987230"
)

if uploaded_file is not None and session_id:
    if st.button("Lancer l'audit d'intégrité", type="primary"):
        with st.spinner("Analyse de la vidéo et comparaison avec Supabase..."):
            # Sauvegarde temporaire du fichier uploadé pour OpenCV
            with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as tmp_file:
                tmp_file.write(uploaded_file.read())
                tmp_path = tmp_file.name

            cloud_records = get_cloud_hashes(session_id)
            
            local_frames = extract_video_hashes(tmp_path, interval_sec=2) #interval_sec=interval)
            os.remove(tmp_path)  # Nettoyage du fichier temporaire

        if not cloud_records:
            st.error(f"Aucune empreinte trouvée dans Supabase pour `{session_id}`.")
        elif not local_frames:
            st.error("Impossible d'extraire des images de cette vidéo.")
        else:
            st.divider()
            total_frames = max(len(cloud_records), len(local_frames))
            nb_compare = min(len(cloud_records), len(local_frames))
            valid_count = 0
            results = []

            for i in range(nb_compare):
                c_item = cloud_records[i]
                l_item = local_frames[i]

                h_cloud = imagehash.hex_to_hash(c_item["hash_value"])
                h_local = imagehash.hex_to_hash(l_item["hash"])
                distance = h_cloud - h_local
                similarity = round((1 - (distance / 64.0)) * 100, 1)

                is_ok = similarity >= threshold
                if is_ok:
                    valid_count += 1

                results.append({
                    "Frame": f"#{c_item['frame_index']}",
                    "Temps (s)": f"{l_item['time_sec']}s",
                    "Hash Cloud": c_item["hash_value"],
                    "Hash Local": l_item["hash"],
                    "Similarité (%)": f"{similarity}%",
                    "Statut": "Conforme" if is_ok else "Altérée",
                    "image": l_item["image"],
                    "is_ok": is_ok
                })

            global_score = round((valid_count / total_frames) * 100, 1)

            # Affichage du Verdict Global
            col1, col2, col3 = st.columns(3)
            col1.metric("Frames conformes", f"{valid_count} / {total_frames}")
            col2.metric("Score d'intégrité", f"{global_score}%")
            col3.metric("Seuil calibré", f"{threshold}%")

            if len(cloud_records) != len(local_frames):
                st.warning(
                    f"Désynchronisation détectée : {len(cloud_records)} empreintes dans le Cloud "
                    f"contre {len(local_frames)} frames extraites dans la vidéo (coupure possible)."
                )

            if valid_count == total_frames:
                st.success("Vidéo authentique : toutes les frames correspondent aux empreintes Cloud.")
            else:
                st.error("Alerte fraude : une ou plusieurs séquences ne correspondent pas aux empreintes Cloud.")

            # Tableau récapitulatif
            st.subheader("Détail frame par frame")
            table_data = [{k: v for k, v in r.items() if k not in ("image", "is_ok")} for r in results]
            st.dataframe(table_data, use_container_width=True)

            # Aperçu visuel des frames extraites
            st.subheader("Aperçu des frames auditées")
            cols = st.columns(min(len(results), 4))
            for idx, r in enumerate(results):
                with cols[idx % 4]:
                    st.image(r["image"], caption=f"{r['Frame']} ({r['Similarité (%)']}) - {r['Statut']}")
