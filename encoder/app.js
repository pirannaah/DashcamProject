// --- CONFIGURATION SUPABASE ---
const SUPABASE_URL = CONFIG.SUPABASE_URL;
const SUPABASE_KEY = CONFIG.SUPABASE_KEY;

// --- VARIABLES ---
const videoElement = document.getElementById('webcam');
const canvasElement = document.getElementById('snapshot');
const context = canvasElement.getContext('2d');
const logsDiv = document.getElementById('logs');

const btnStart = document.getElementById('btn-start');
const btnRecord = document.getElementById('btn-record');
const btnStop = document.getElementById('btn-stop');
const btnDownload = document.getElementById('btn-download');

let mediaStream = null;
let recordingInterval = null;
let frameIndex = 0;
const sessionId = "session_" + Date.now();

//variables de sauvegarde vidéo
let mediaRecorder = null;
let recordedChunks = []; // stock les morceaux de la vidéo
let videoBlobUrl = null ; //URL locale de la vidéo finale


// --- Afficher un log ---
function logMsg(msg) {
    logsDiv.innerHTML += `<div>[${new Date().toLocaleTimeString()}] ${msg}</div>`;
    logsDiv.scrollTop = logsDiv.scrollHeight;
}

//////////////////////////ETAPE 1 : ALLUMER LA CAMÉRA//////////////////////
btnStart.addEventListener('click', async () => {
    try {
        // Demande l'accès à la webcam au navigateur
        mediaStream = await navigator.mediaDevices.getUserMedia({ video: true });
        videoElement.srcObject = mediaStream;

        //enregistrement :
        mediaRecorder = new MediaRecorder(mediaStream, {mimeType: 'video/webm'});
        //a chaque fois que la cam produit un morceau de vidéo on le stocke
        mediaRecorder.ondataavailable = (event) => {
            if(event.data.size >0 ){
                recordedChunks.push(event.data);
            }
        };

        //quand l'enregistrement s'arrête, on assemble les morceaux
        mediaRecorder.onstop = () => {
            const blob = new Blob(recordedChunks, { type:'video/webm'});
            videoBlobUrl = URL.createObjectURL(blob); //créé lien de téléchargement
            btnDownload.disabled = false ;//Activation bouton download
            logMsg("Fichier vidéo prêt à être télécharger (webm)");

        }

        
        logMsg("Caméra connectée.");
        
        btnStart.disabled = true;
        btnRecord.disabled = false;
        btnStop.disabled = false;
    } catch (err) {
        logMsg("Erreur accès caméra : " + err.message);
    }
});

////////////////////////ETAPE 2 : LANCER L'ENREGISTREMENT///////////////
btnRecord.addEventListener('click', () => {
    logMsg(`Début de l'enregistrement (Session: ${sessionId})`);
    
    //lancement enregistrement vraie vidéo
    recordedChunks = [];
    mediaRecorder.start();
    
    btnRecord.disabled = true;
    // défini taille canva
    canvasElement.width = videoElement.videoWidth;
    canvasElement.height = videoElement.videoHeight;

    // toutes les 2 secondes (2000 ms), on capture une frame
    recordingInterval = setInterval(captureAndSendFrame, 2000);
});

////////////////////////////////ETAPE 3 : ARRETER TOUT///////////////////////////////
btnStop.addEventListener('click', () => {
    if (recordingInterval) clearInterval(recordingInterval);
    
    //couper vraie vidéo
    if(mediaRecorder && mediaRecorder.state !=='inactive'){
        mediaRecorder.stop();
    }

    // couper le flux de la caméra
    if (mediaStream) {
        mediaStream.getTracks().forEach(track => track.stop());
    }
    videoElement.srcObject = null;

    logMsg("Enregistrement et caméra arrêtés.");
    
    btnStart.disabled = false;
    btnRecord.disabled = true;
    btnStop.disabled = true;
});

////////////////////////ETAPE 4 : DOWNLOAD VIDEO//////////////
btnDownload.addEventListener('click', () =>{
    const a = document.createElement('a');
    a.style.display = 'none';
    a.href = videoBlobUrl;
    a.download = `dashcam_${sessionId}.webm`;
    document.body.appendChild(a);

    a.click();

    setTimeout(() => {
        document.body.removeChild(a);
        window.URL.revokeObjectURL(videoBlobUrl);
    }, 100);

    logMsg("Téléchargement vidéo lancé.");
})


////////////////////Capture et Envoi//////////////////////////
async function captureAndSendFrame() {
    frameIndex++;

    // 1. Dessiner la frame actuelle de la vidéo sur le canvas
    context.drawImage(videoElement, 0, 0, canvasElement.width, canvasElement.height);
    
    // 2. Extraire l'image sous forme de données brutes (Base64)
    // Pour alléger l'envoi, on la compresse en JPEG de basse qualité
    const imageData = canvasElement.toDataURL('image/jpeg', 0.5); 

    // 3. Créer un Hash de cette image (Ici on simule avec l'API WebCrypto)
    // NB: Pour le VRAI projet plus tard, c'est ici qu'on implémentera le "pHash" (Perceptual Hash)
    const hashBuffer = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(imageData));
    const hashArray = Array.from(new Uint8Array(hashBuffer));
    const hashHex = hashArray.map(b => b.toString(16).padStart(2, '0')).join('');

    const timestamp = new Date().toISOString();

    // prépa des données pour Supabase
    const payload = {
        session_id: sessionId,
        frame_index: frameIndex,
        timestamp: timestamp,
        hash_value: hashHex 
    };

    // Envoi vers Supabase
    try {
        const response = await fetch(`${SUPABASE_URL}/rest/v1/fingerprints`, {
            method: 'POST',
            headers: {
                'apikey': SUPABASE_KEY,
                'Authorization': `Bearer ${SUPABASE_KEY}`,
                'Content-Type': 'application/json',
                'Prefer': 'return=minimal'
            },
            body: JSON.stringify(payload)
        });

        if (response.ok) {
            logMsg(`ENVOI OK - Frame ${frameIndex} | Hash: ${hashHex.substring(0,8)}...`);
        } else {
            logMsg(`Erreur Supabase (Frame ${frameIndex})`);
        }
    } catch (error) {
        logMsg(`Erreur Réseau: ${error.message}`);
    }
}