import os
import time
import urllib.request
from collections import deque, Counter

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

# =====================================================================
# 1. CARPETAS Y MODELOS
# =====================================================================
CARPETA_BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA_MODELOS = os.path.join(CARPETA_BASE, "modelos")
CARPETA_FONDOS = os.path.join(CARPETA_BASE, "fondos")   # Mete aquí tus fotos .jpg/.png

MODELOS = {
    "gestos": ("gesture_recognizer.task",
               "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task"),
    "cara": ("face_landmarker.task",
             "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"),
    "cuerpo": ("pose_landmarker_lite.task",
               "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task"),
    "objetos": ("efficientdet_lite0.tflite",
                "https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/1/efficientdet_lite0.tflite"),
    # NUEVO: modelo de segmentación (separa persona / fondo píxel a píxel)
    "segmentacion": ("selfie_segmenter.tflite",
                     "https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter/float16/latest/selfie_segmenter.tflite"),
}


def ruta_modelo(clave):
    """Devuelve la ruta del modelo y lo descarga si todavía no existe."""
    nombre, url = MODELOS[clave]
    os.makedirs(CARPETA_MODELOS, exist_ok=True)
    ruta = os.path.join(CARPETA_MODELOS, nombre)
    if not os.path.exists(ruta):
        print(f"Descargando {nombre}... (solo la primera vez)")
        urllib.request.urlretrieve(url, ruta)
    return ruta


# =====================================================================
# 2. CONFIGURACIÓN DEL CAMBIO DE FONDO POR DEDOS
# =====================================================================
# Puedes cambiar qué fondo va con cada número de dedos aquí
MAPA_DEDOS = {
    0: "original",
    1: "desenfocado",
    2: "blanco_negro",
    3: "color",
    4: "imagen",
    5: "invisible",
}
NOMBRES_FONDO = {
    "original": "Fondo real", "desenfocado": "Desenfocado", "blanco_negro": "Blanco y negro",
    "color": "Color liso", "imagen": "Imagen", "invisible": "Invisible",
}
TIEMPO_CONFIRMAR = 1.0       # Segundos que hay que mantener los dedos para cambiar de fondo
COLOR_LISO = (0, 177, 64)    # Color del fondo liso en BGR (verde croma)

# =====================================================================
# 3. DATOS FIJOS: esqueletos, índices y traducciones
# =====================================================================
CONEXIONES_MANO = [(0, 1), (1, 2), (2, 3), (3, 4),
                   (0, 5), (5, 6), (6, 7), (7, 8),
                   (5, 9), (9, 10), (10, 11), (11, 12),
                   (9, 13), (13, 14), (14, 15), (15, 16),
                   (13, 17), (17, 18), (18, 19), (19, 20),
                   (0, 17)]
PUNTAS_DEDOS = [4, 8, 12, 16, 20]

CONEXIONES_CUERPO = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16),
                     (11, 23), (12, 24), (23, 24),
                     (23, 25), (25, 27), (27, 31), (24, 26), (26, 28), (28, 32)]

OJO_1 = [33, 160, 158, 133, 153, 144]
OJO_2 = [362, 385, 387, 263, 373, 380]
LABIOS = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]

# cv2.putText no pinta tildes ni ñ → textos de pantalla sin ellas
GESTOS = {
    "Thumb_Up": "Pulgar arriba", "Thumb_Down": "Pulgar abajo", "Victory": "Victoria",
    "Open_Palm": "Mano abierta", "Closed_Fist": "Mano cerrada",
    "Pointing_Up": "Apunta arriba", "ILoveYou": "Te quiero",
}

OBJETOS_ES = {
    "person": "persona", "cell phone": "movil", "cup": "taza", "bottle": "botella", "book": "libro",
    "laptop": "portatil", "keyboard": "teclado", "mouse": "raton", "chair": "silla", "backpack": "mochila",
    "scissors": "tijeras", "remote": "mando", "tv": "pantalla", "clock": "reloj",
    "handbag": "bolso", "umbrella": "paraguas", "banana": "platano", "apple": "manzana", "orange": "naranja",
    "dog": "perro", "cat": "gato", "car": "coche", "bicycle": "bici", "spoon": "cuchara", "fork": "tenedor",
    "knife": "cuchillo", "potted plant": "planta", "teddy bear": "peluche", "toothbrush": "cepillo dientes",
    "wine glass": "copa", "bowl": "cuenco", "dining table": "mesa", "couch": "sofa", "bed": "cama",
}


# =====================================================================
# 4. CREAR LOS DETECTORES
# =====================================================================
def crear_detectores():
    VIDEO = vision.RunningMode.VIDEO

    gestos = vision.GestureRecognizer.create_from_options(vision.GestureRecognizerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=ruta_modelo("gestos")),
        running_mode=VIDEO, num_hands=2,
        min_hand_detection_confidence=0.6, min_hand_presence_confidence=0.6,
        min_tracking_confidence=0.5))

    cara = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=ruta_modelo("cara")),
        running_mode=VIDEO, num_faces=2, output_face_blendshapes=True))

    cuerpo = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=ruta_modelo("cuerpo")),
        running_mode=VIDEO, num_poses=1))

    objetos = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(
        base_options=mp_python.BaseOptions(model_asset_path=ruta_modelo("objetos")),
        running_mode=VIDEO, max_results=8, score_threshold=0.45))

    # NUEVO: segmentador. output_confidence_masks=True → máscara con valores 0-1 (bordes suaves)
    segmentador = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
        base_options=mp_python.BaseOptions(model_asset_path=ruta_modelo("segmentacion")),
        running_mode=VIDEO, output_confidence_masks=True, output_category_mask=False))

    return gestos, cara, cuerpo, objetos, segmentador


# =====================================================================
# 5. FUNCIONES DE AYUDA
# =====================================================================
def texto(img, txt, pos, color=(255, 255, 255), escala=0.6):
    """Texto con fondo negro para que se lea sobre cualquier imagen."""
    (tw, th), base = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, escala, 2)
    x, y = int(pos[0]), int(max(pos[1], th + 6))
    cv2.rectangle(img, (x, y - th - 6), (x + tw + 6, y + base - 2), (0, 0, 0), -1)
    cv2.putText(img, txt, (x + 3, y - 3), cv2.FONT_HERSHEY_SIMPLEX, escala, color, 2, cv2.LINE_AA)


def a_pixeles(landmarks, w, h):
    """Coordenadas normalizadas (0-1) de MediaPipe → píxeles."""
    return np.array([(int(lm.x * w), int(lm.y * h)) for lm in landmarks], dtype=np.int32)


def dist(a, b):
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


def contar_dedos(p):
    """Un dedo está estirado si su punta está más lejos de la muñeca que su articulación media."""
    n = 0
    for punta, articulacion in [(8, 6), (12, 10), (16, 14), (20, 18)]:
        if dist(p[punta], p[0]) > dist(p[articulacion], p[0]):
            n += 1
    if dist(p[4], p[17]) > dist(p[3], p[17]) and dist(p[4], p[9]) > dist(p[3], p[9]):
        n += 1
    return n


def contar_total(res, w, h):
    """Suma los dedos de todas las manos. Devuelve None si no hay ninguna mano a la vista."""
    if res is None or not res.hand_landmarks:
        return None
    return sum(contar_dedos(a_pixeles(m, w, h)) for m in res.hand_landmarks)


# Lectura/escritura de imágenes que funciona aunque la ruta tenga tildes o ñ
# (cv2.imread/imwrite fallan en Windows con esos caracteres)
def leer_imagen(ruta):
    datos = np.fromfile(ruta, dtype=np.uint8)
    return cv2.imdecode(datos, cv2.IMREAD_COLOR)


def guardar_imagen(ruta, img):
    ext = os.path.splitext(ruta)[1]
    ok, buf = cv2.imencode(ext, img)
    if ok:
        buf.tofile(ruta)


# =====================================================================
# 6. FONDOS
# =====================================================================
def crear_fondos_ejemplo():
    """Si la carpeta 'fondos' está vacía, genera dos imágenes de ejemplo por código."""
    os.makedirs(CARPETA_FONDOS, exist_ok=True)
    w, h = 1280, 720

    # --- Atardecer en el mar (degradado + sol + agua) ---
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]       # 0 arriba → 1 abajo
    arriba = np.array([110, 40, 90], dtype=np.float32)              # Morado (BGR)
    abajo = np.array([60, 140, 255], dtype=np.float32)              # Naranja (BGR)
    cielo = arriba * (1 - t) + abajo * t                            # Mezcla progresiva
    atardecer = np.broadcast_to(cielo, (h, w, 3)).astype(np.uint8).copy()
    cv2.circle(atardecer, (w // 2, int(h * 0.72)), 120, (120, 220, 255), -1)   # Sol
    atardecer[int(h * 0.72):] = (90, 50, 25)                                   # Mar
    for y in range(int(h * 0.74), h, 18):                                       # Reflejos
        cv2.line(atardecer, (w // 2 - 100, y), (w // 2 + 100, y), (120, 200, 255), 2)
    atardecer = cv2.GaussianBlur(atardecer, (0, 0), 2)
    guardar_imagen(os.path.join(CARPETA_FONDOS, "atardecer.jpg"), atardecer)

    # --- Espacio (estrellas + planeta) ---
    espacio = np.zeros((h, w, 3), dtype=np.uint8)
    espacio[:] = (30, 10, 10)
    rng = np.random.default_rng(1)
    for _ in range(500):
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        brillo = int(rng.integers(120, 256))
        cv2.circle(espacio, (x, y), int(rng.integers(1, 3)), (brillo, brillo, brillo), -1)
    cv2.circle(espacio, (int(w * 0.8), int(h * 0.3)), 110, (60, 120, 200), -1)
    cv2.ellipse(espacio, (int(w * 0.8), int(h * 0.3)), (190, 35), -15, 0, 360, (150, 200, 230), 3)
    guardar_imagen(os.path.join(CARPETA_FONDOS, "espacio.jpg"), espacio)


def cargar_fondos():
    """Carga todas las imágenes de la carpeta 'fondos'."""
    os.makedirs(CARPETA_FONDOS, exist_ok=True)
    exts = (".jpg", ".jpeg", ".png")
    archivos = sorted(f for f in os.listdir(CARPETA_FONDOS) if f.lower().endswith(exts))
    if not archivos:
        crear_fondos_ejemplo()
        archivos = sorted(f for f in os.listdir(CARPETA_FONDOS) if f.lower().endswith(exts))

    imagenes, nombres = [], []
    for f in archivos:
        img = leer_imagen(os.path.join(CARPETA_FONDOS, f))
        if img is not None:
            imagenes.append(img)
            nombres.append(os.path.splitext(f)[0])
    print(f"Fondos cargados: {nombres}")
    return imagenes, nombres


def ajustar_a_pantalla(fondo, w, h):
    """Escala la imagen para cubrir todo el vídeo SIN deformarla y recorta lo que sobra."""
    fh, fw = fondo.shape[:2]
    escala = max(w / fw, h / fh)
    nw, nh = int(fw * escala + 0.5), int(fh * escala + 0.5)
    r = cv2.resize(fondo, (nw, nh))
    x0, y0 = (nw - w) // 2, (nh - h) // 2
    return r[y0:y0 + h, x0:x0 + w]


def construir_fondo(modo, img, fondos, idx, fondo_guardado, cache):
    """Devuelve la imagen que irá DETRÁS de la persona, o None si no hay que cambiar nada."""
    h, w = img.shape[:2]

    if modo == "desenfocado":
        # Truco de velocidad: se reduce, se desenfoca y se vuelve a ampliar (mucho más rápido)
        peq = cv2.resize(img, (w // 4, h // 4))
        peq = cv2.GaussianBlur(peq, (0, 0), 6)
        return cv2.resize(peq, (w, h))

    if modo == "blanco_negro":
        gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        return cv2.cvtColor(gris, cv2.COLOR_GRAY2BGR)

    if modo == "color":
        fondo = np.empty_like(img)
        fondo[:] = COLOR_LISO
        return fondo

    if modo == "imagen" and fondos:
        clave = (idx, w, h)
        if clave not in cache:                       # Se redimensiona solo una vez y se guarda
            cache[clave] = ajustar_a_pantalla(fondos[idx], w, h)
        return cache[clave]

    if modo == "invisible" and fondo_guardado is not None and fondo_guardado.shape == img.shape:
        return fondo_guardado

    return None   # "original" (o invisible sin fondo guardado): no se toca la imagen


def obtener_mascara(segmentador, mp_img, ts, forma, estado):
    """Pide la máscara persona/fondo al modelo y la limpia para que los bordes queden bien."""
    res = segmentador.segment_for_video(mp_img, ts)
    masks = res.confidence_masks

    # Si el modelo devuelve varias máscaras, la 0 es el fondo → persona = 1 - fondo
    if len(masks) > 1:
        m = 1.0 - np.array(masks[0].numpy_view(), dtype=np.float32)
    else:
        m = np.array(masks[0].numpy_view(), dtype=np.float32)
    if m.ndim == 3:
        m = m[..., 0]

    h, w = forma
    if m.shape != (h, w):
        m = cv2.resize(m, (w, h))

    # 1) Suavizado espacial: quita los bordes "de sierra"
    m = cv2.GaussianBlur(m, (0, 0), 3)

    # 2) Suavizado temporal: se mezcla con la máscara anterior → el borde no tiembla
    if estado["mascara"] is not None and estado["mascara"].shape == m.shape:
        m = 0.6 * m + 0.4 * estado["mascara"]
    estado["mascara"] = m

    # 3) Aumentar contraste: lo dudoso (<0.3) pasa a fondo y lo bastante seguro (>0.7) a persona.
    #    Así desaparece el "halo" del fondo real alrededor de la silueta
    return np.clip((m - 0.3) / 0.4, 0, 1)


def actualizar_selector(sel, dedos, ahora):
    """Controla que el número de dedos se mantenga TIEMPO_CONFIRMAR segundos.
    Devuelve (dedos_confirmados o None, progreso de 0 a 1)."""
    if dedos is None or dedos not in MAPA_DEDOS:
        sel["candidato"] = None
        return None, 0.0
    if dedos != sel["candidato"]:                     # Ha cambiado el número → reinicia el temporizador
        sel["candidato"], sel["inicio"], sel["usado"] = dedos, ahora, False
    if sel["usado"]:                                  # Ya se aplicó: hay que cambiar de número para volver a activar
        return None, 0.0
    progreso = (ahora - sel["inicio"]) / TIEMPO_CONFIRMAR
    if progreso >= 1.0:
        sel["usado"] = True
        return dedos, 1.0
    return None, progreso


# =====================================================================
# 7. FUNCIONES DE DIBUJO
# =====================================================================
def dibujar_manos(img, res):
    h, w = img.shape[:2]
    for i, mano in enumerate(res.hand_landmarks):
        p = a_pixeles(mano, w, h)
        for a, b in CONEXIONES_MANO:
            cv2.line(img, tuple(p[a]), tuple(p[b]), (0, 200, 255), 2)
        for punto in p:
            cv2.circle(img, tuple(punto), 3, (255, 255, 255), -1)
        for t in PUNTAS_DEDOS:
            cv2.circle(img, tuple(p[t]), 6, (0, 0, 255), -1)

        lado = "derecha" if res.handedness[i][0].category_name == "Right" else "izquierda"
        dedos = contar_dedos(p)

        gesto = ""
        if res.gestures and res.gestures[i]:
            g = res.gestures[i][0]
            if g.category_name in GESTOS and g.score > 0.6:
                gesto = GESTOS[g.category_name]

        x1, y1 = p.min(axis=0) - 15
        x2, y2 = p.max(axis=0) + 15
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 200, 255), 2)
        texto(img, f"Mano {lado}: {dedos} dedos", (x1, y1 - 5), (0, 200, 255))
        if gesto:
            texto(img, gesto, (x1, y2 + 25), (0, 255, 255))


def dibujar_caras(img, res):
    h, w = img.shape[:2]
    for i, cara in enumerate(res.face_landmarks):
        p = a_pixeles(cara, w, h)
        x1, y1 = p.min(axis=0)
        x2, y2 = p.max(axis=0)
        cv2.rectangle(img, (x1, y1), (x2, y2), (255, 0, 0), 2)
        cv2.polylines(img, [p[OJO_1]], True, (0, 255, 0), 1)
        cv2.polylines(img, [p[OJO_2]], True, (0, 255, 0), 1)
        cv2.polylines(img, [p[LABIOS]], True, (0, 0, 255), 1)
        cv2.circle(img, tuple(p[1]), 4, (255, 0, 255), -1)

        estados = []
        if res.face_blendshapes:
            bs = {c.category_name: c.score for c in res.face_blendshapes[i]}
            ojo_a = bs.get("eyeBlinkLeft", 0) > 0.5
            ojo_b = bs.get("eyeBlinkRight", 0) > 0.5
            if ojo_a and ojo_b:
                estados.append("Ojos cerrados")
            elif ojo_a or ojo_b:
                estados.append("Guino")
            if (bs.get("mouthSmileLeft", 0) + bs.get("mouthSmileRight", 0)) / 2 > 0.5:
                estados.append("Sonrisa")
            if bs.get("jawOpen", 0) > 0.4:
                estados.append("Boca abierta")
            if bs.get("browInnerUp", 0) > 0.6:
                estados.append("Sorpresa")

        texto(img, "Cara", (x1, y1 - 5), (255, 0, 0))
        for k, e in enumerate(estados):
            texto(img, e, (x1, y2 + 25 + k * 25), (255, 255, 0))


def dibujar_cuerpo(img, res):
    h, w = img.shape[:2]
    for cuerpo in res.pose_landmarks:
        p = a_pixeles(cuerpo, w, h)
        visible = [lm.visibility > 0.5 for lm in cuerpo]
        for a, b in CONEXIONES_CUERPO:
            if visible[a] and visible[b]:
                cv2.line(img, tuple(p[a]), tuple(p[b]), (255, 0, 255), 3)
        for idx in range(11, 33):
            if visible[idx]:
                cv2.circle(img, tuple(p[idx]), 5, (255, 255, 255), -1)
        if visible[0] and visible[15] and visible[16]:
            if p[15][1] < p[0][1] and p[16][1] < p[0][1]:
                texto(img, "MANOS ARRIBA!", (w // 2 - 90, 60), (0, 0, 255), 0.9)


def dibujar_objetos(img, detecciones):
    for d in detecciones:
        cat = d.categories[0]
        nombre = OBJETOS_ES.get(cat.category_name, cat.category_name)
        b = d.bounding_box
        x, y, w, h = b.origin_x, b.origin_y, b.width, b.height
        cv2.rectangle(img, (x, y), (x + w, y + h), (0, 255, 0), 2)
        texto(img, f"{nombre} {int(cat.score * 100)}%", (x, y - 5), (0, 255, 0))


# --- Detector Haar (el de clase), para comparar ---
faceCascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
eyeCascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_eye_tree_eyeglasses.xml')
clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))


def dibujar_haar(img):
    gray = clahe.apply(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    for (x, y, w, h) in faceCascade.detectMultiScale(gray, 1.1, 6, minSize=(80, 80)):
        cv2.rectangle(img, (x, y), (x + w, y + h), (0, 128, 255), 2)
        texto(img, "Haar", (x, y + h + 25), (0, 128, 255))
        roi = gray[y:y + int(h * 0.6), x:x + w]
        for (ex, ey, ew, eh) in eyeCascade.detectMultiScale(roi, 1.1, 8, minSize=(w // 10, w // 10))[:2]:
            cv2.rectangle(img, (x + ex, y + ey), (x + ex + ew, y + ey + eh), (0, 128, 255), 2)


# =====================================================================
# 8. PROGRAMA PRINCIPAL
# =====================================================================
def main():
    gestos, cara, cuerpo, objetos, segmentador = crear_detectores()
    fondos, nombres_fondos = cargar_fondos()
    cache_fondos = {}

    cap = cv2.VideoCapture(0)  # En Windows, si tarda en abrir: cv2.VideoCapture(0, cv2.CAP_DSHOW)
    cap.set(3, 1280)
    cap.set(4, 720)
    if not cap.isOpened():
        print("No se pudo abrir la camara")
        return

    activo = {"manos": True, "cara": False, "cuerpo": False, "objetos": False, "haar": False, "fondo": True}

    # Estado del fondo
    modo_fondo = "desenfocado"
    idx_fondo = 0
    fondo_guardado = None             # Foto del fondo vacío para el modo invisible
    captura_en = None                 # Momento en que se hará esa foto (cuenta atrás)
    estado_mascara = {"mascara": None}
    historial_dedos = deque(maxlen=7) # Últimos 7 conteos → se usa el más repetido (evita saltos)
    selector = {"candidato": None, "inicio": 0.0, "usado": False}

    ts_anterior = 0
    fps = 0.0
    t_anterior = time.time()
    n_frame = 0
    ultimos_objetos = []

    while True:
        ret, img = cap.read()
        if not ret:
            print("No se pudo leer la camara")
            break

        img = cv2.flip(img, 1)
        alto, ancho = img.shape[:2]
        n_frame += 1
        ahora = time.time()
        frame_original = img.copy()

        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        ts = max(int(ahora * 1000), ts_anterior + 1)
        ts_anterior = ts

        # Las manos se analizan si se quieren dibujar O si hacen falta para elegir el fondo
        res_manos = None
        if activo["manos"] or activo["fondo"]:
            res_manos = gestos.recognize_for_video(mp_img, ts)
        conteo = contar_total(res_manos, ancho, alto)

        # --- Cuenta atrás para guardar el fondo vacío (tecla F) ---
        restante = 0
        if captura_en is not None:
            restante = captura_en - ahora
            if restante <= 0:
                fondo_guardado = frame_original.copy()
                captura_en = None
                print("Fondo vacio guardado")

        # --- CAMBIO DE FONDO ---
        progreso = 0.0
        if activo["fondo"]:
            historial_dedos.append(conteo)
            dedos_estables = Counter(historial_dedos).most_common(1)[0][0]
            confirmado, progreso = actualizar_selector(selector, dedos_estables, ahora)

            if confirmado is not None:
                nuevo = MAPA_DEDOS[confirmado]
                # Si ya estábamos en "imagen" y se vuelven a mostrar 4 dedos → siguiente imagen
                if nuevo == "imagen" and modo_fondo == "imagen" and fondos:
                    idx_fondo = (idx_fondo + 1) % len(fondos)
                modo_fondo = nuevo

            fondo = construir_fondo(modo_fondo, img, fondos, idx_fondo, fondo_guardado, cache_fondos)
            if fondo is not None:
                mascara = obtener_mascara(segmentador, mp_img, ts, (alto, ancho), estado_mascara)
                m3 = mascara[..., None]   # (alto, ancho) → (alto, ancho, 1) para multiplicar por los 3 canales
                # ALPHA BLENDING: persona donde la máscara es 1, fondo nuevo donde es 0
                img = (img.astype(np.float32) * m3 + fondo.astype(np.float32) * (1 - m3)).astype(np.uint8)

        # --- DETECTORES (se dibujan encima del fondo ya cambiado) ---
        if activo["objetos"]:
            if n_frame % 3 == 0:
                ultimos_objetos = objetos.detect_for_video(mp_img, ts).detections
            dibujar_objetos(img, ultimos_objetos)
        if activo["cuerpo"]:
            dibujar_cuerpo(img, cuerpo.detect_for_video(mp_img, ts))
        if activo["haar"]:
            dibujar_haar(img)
        if activo["cara"]:
            dibujar_caras(img, cara.detect_for_video(mp_img, ts))
        if activo["manos"] and res_manos is not None:
            dibujar_manos(img, res_manos)

        # --- PANEL DE INFORMACIÓN ---
        fps = 0.9 * fps + 0.1 * (1.0 / max(ahora - t_anterior, 1e-6))
        t_anterior = ahora
        texto(img, f"FPS: {fps:.0f}", (10, 30), (0, 255, 0))
        y = 60
        for tecla, nombre in [("1", "manos"), ("2", "cara"), ("3", "cuerpo"),
                              ("4", "objetos"), ("5", "haar"), ("6", "fondo")]:
            on = activo[nombre]
            texto(img, f"[{tecla}] {nombre}: {'ON' if on else 'off'}", (10, y),
                  (0, 255, 0) if on else (150, 150, 150), 0.5)
            y += 25
        texto(img, "[F] guardar fondo vacio   [ESC] salir", (10, y), (200, 200, 200), 0.5)

        if conteo is not None:
            texto(img, f"Dedos: {conteo}", (ancho - 160, 40), (0, 255, 255), 0.8)

        if activo["fondo"]:
            nombre = NOMBRES_FONDO[modo_fondo]
            if modo_fondo == "imagen" and fondos:
                nombre += f" ({nombres_fondos[idx_fondo]})"
            texto(img, f"Fondo: {nombre}", (10, alto - 45), (255, 255, 0), 0.6)
            texto(img, "0 real | 1 desenfoque | 2 B/N | 3 color | 4 imagen | 5 invisible",
                  (10, alto - 15), (220, 220, 220), 0.5)

            # Barra de progreso mientras se mantienen los dedos
            if 0 < progreso < 1 and selector["candidato"] is not None:
                destino = NOMBRES_FONDO[MAPA_DEDOS[selector["candidato"]]]
                bx, by, bw = ancho // 2 - 150, 130, 300
                texto(img, f"Cambiando a: {destino}", (bx, by - 10), (0, 255, 255))
                cv2.rectangle(img, (bx, by), (bx + bw, by + 15), (255, 255, 255), 2)
                cv2.rectangle(img, (bx, by), (bx + int(bw * progreso), by + 15), (0, 255, 255), -1)

            if modo_fondo == "invisible" and fondo_guardado is None and captura_en is None:
                texto(img, "Modo invisible: pulsa F y sal de la imagen", (ancho // 2 - 220, alto // 2), (0, 0, 255), 0.7)

        if captura_en is not None:
            texto(img, f"Guardando fondo en {int(restante) + 1}... SAL DE LA IMAGEN",
                  (ancho // 2 - 260, alto // 2), (0, 0, 255), 0.8)

        cv2.imshow("Vision artificial", img)

        # --- TECLADO ---
        k = cv2.waitKey(1) & 0xff
        if k == 27:
            break
        teclas = {ord("1"): "manos", ord("2"): "cara", ord("3"): "cuerpo",
                  ord("4"): "objetos", ord("5"): "haar", ord("6"): "fondo"}
        if k in teclas:
            activo[teclas[k]] = not activo[teclas[k]]
        if k in (ord("f"), ord("F")):
            captura_en = time.time() + 3   # 3 segundos para salir de la imagen

    cap.release()
    cv2.destroyAllWindows()
    for d in (gestos, cara, cuerpo, objetos, segmentador):
        d.close()


if __name__ == "__main__":
    main()