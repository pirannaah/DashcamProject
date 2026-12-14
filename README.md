# 🚗 Dashcam Cloud — Système de vérification d'intégrité vidéo

Prototype (Proof of Concept) d'un système de collecte et d'audit d'empreintes vidéo temps réel destiné aux compagnies d'assurance.

## 📋 Présentation du projet

Dans le cadre d'un sinistre automobile, une vidéo embarquée (dashcam) peut être altérée par un tiers (coupure d'une séquence compromettante, floutage, modification de pixels). Envoyer un flux vidéo HD en continu vers le Cloud étant trop coûteux en bande passante et en stockage, ce projet repose sur un mécanisme de **scellé numérique léger** :

1. **L'Encoder (Véhicule — HTML/CSS/JS) :** Capture le flux caméra en temps réel, enregistre la vidéo localement (`.webm`) et extrait une image toutes les 2 secondes pour en calculer le **Perceptual Hash (`dHash`)**. Cette empreinte de 16 caractères est envoyée en direct vers le Cloud avec son index chronologique.
2. **Le Cloud (Supabase / PostgreSQL) :** Stocke uniquement les métadonnées (`session_id`, `frame_index`, `timestamp`, `hash_value`), servant de mémoire témoin infalsifiable.
3. **Le Décodeur (Assureur — Python / OpenCV / Streamlit) :** Permet à l'assureur d'auditer *a posteriori* la vidéo fournie par le conducteur. Il compare les empreintes recalculées sur la vidéo locale avec celles enregistrées dans le Cloud via la **distance de Hamming** et un seuil de similarité calibrable.

---

## 🏗️ Architecture du dépôt

```text
├── .env.example              # Modèle des variables d'environnement Python
├── .gitignore                # Exclusion des clés API, vidéos locales et du .venv
├── README.md                 # Documentation et guide d'installation
├── encoder/                  # Application Web embarquée (Dashcam)
│   ├── index.html            # Interface utilisateur
│   ├── style.css             # Feuille de style
│   ├── config.example.js     # Modèle de configuration API navigateur
│   └── app.js                # Capture caméra, calcul dHash et envoi Cloud
└── decoder/                  # Application d'audit Assureur
    └── app_decoder.py        # Interface Streamlit, extraction OpenCV et audit Hamming
