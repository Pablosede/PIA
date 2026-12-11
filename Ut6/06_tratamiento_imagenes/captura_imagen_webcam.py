import numpy as np
import cv2

# ---------------------------------------------------------------
# 1. CLASIFICADORES HAAR
# ---------------------------------------------------------------
faceCascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
# Esta cascada de ojos funciona mejor que 'haarcascade_eye.xml' y además detecta ojos con gafas
eyeCascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_eye_tree_eyeglasses.xml')

# CLAHE: ecualización de contraste "por zonas". Mejora la detección con poca luz
clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

# ---------------------------------------------------------------
# 2. PARÁMETROS DE SUAVIZADO (quitan el parpadeo)
# ---------------------------------------------------------------
ALPHA = 0.35          # Cuánto se fía de la detección nueva (0-1). Más bajo = más suave
MAX_PERDIDOS = 6      # Fotogramas que se mantiene un recuadro aunque el detector no lo vea
MIN_ACIERTOS_CARA = 3 # Fotogramas detectando una cara antes de darla por buena
MIN_ACIERTOS_OJO = 3  # Lo mismo para los ojos

# ---------------------------------------------------------------
# 3. MENÚ: (tecla, modo interno, texto que se ve en pantalla)
#    Ojo: cv2.putText no pinta tildes ni ñ, por eso van sin ellas
# ---------------------------------------------------------------
OPCIONES_MENU = [
    ('1', 'deteccion',  'Deteccion (cara y ojos)'),
    ('2', 'desenfocar', 'Desenfocar cara (GaussianBlur)'),
    ('3', 'pixelar',    'Pixelar cara'),
    ('4', 'censurar',   'Censurar ojos'),
    ('5', 'fondo',      'Desenfocar fondo'),
    ('6', 'voltear',    'Cara del reves'),
]
TECLA_A_MODO = {ord(t): modo for t, modo, _ in OPCIONES_MENU}


# ---------------------------------------------------------------
# 4. SEGUIMIENTO (igual que antes)
# ---------------------------------------------------------------
def iou(a, b):
    """Cuánto se solapan dos rectángulos (0 = nada, 1 = idénticos)."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0


def actualizar_seguimiento(tracks, detecciones):
    """Empareja las detecciones nuevas con las anteriores y suaviza sus posiciones."""
    usadas = set()
    for t in tracks:
        mejor_iou, mejor_i = 0, -1
        for i, d in enumerate(detecciones):
            if i in usadas:
                continue
            v = iou(t['box'], d)
            if v > mejor_iou:
                mejor_iou, mejor_i = v, i
        if mejor_iou > 0.3:
            d = np.array(detecciones[mejor_i], dtype=float)
            t['box'] = ALPHA * d + (1 - ALPHA) * t['box']   # Media móvil → movimiento suave
            t['perdidos'] = 0
            t['aciertos'] += 1
            usadas.add(mejor_i)
        else:
            t['perdidos'] += 1
    for i, d in enumerate(detecciones):
        if i not in usadas:
            tracks.append({'box': np.array(d, dtype=float), 'perdidos': 0, 'aciertos': 1, 'ojos': []})
    tracks[:] = [t for t in tracks if t['perdidos'] <= MAX_PERDIDOS]
    return tracks


# ---------------------------------------------------------------
# 5. EFECTOS SOBRE LA ROI (Region Of Interest)
# ---------------------------------------------------------------
def desenfocar_roi(img, x, y, w, h):
    """EL DE LA DIAPOSITIVA: recortar la ROI, desenfocarla y volver a pegarla."""
    # Get region of interest
    roi = img[y:y + h, x:x + w]

    # Tamaño del kernel proporcional a la cara (tiene que ser IMPAR → "| 1" lo fuerza).
    # En la diapositiva es fijo (83, 83); así se adapta a caras cerca o lejos de la cámara
    k = max(3, (w // 3) | 1)

    # Applying a gaussian blur over this new rectangle area
    roi = cv2.GaussianBlur(roi, (k, k), 30)

    # Impose this blurred image on original image to get final image
    img[y:y + roi.shape[0], x:x + roi.shape[1]] = roi


def pixelar_roi(img, x, y, w, h, bloques=12):
    """Efecto mosaico: se reduce la ROI a 12x12 píxeles y se vuelve a ampliar SIN suavizar."""
    roi = img[y:y + h, x:x + w]
    peq = cv2.resize(roi, (bloques, bloques), interpolation=cv2.INTER_LINEAR)
    img[y:y + h, x:x + w] = cv2.resize(peq, (w, h), interpolation=cv2.INTER_NEAREST)  # NEAREST = cuadraditos


def censurar_ojos(img, x, y, w, h, ojos):
    """Barra negra a la altura de los ojos."""
    if ojos:
        # Si se han detectado ojos, la barra cubre desde el más alto hasta el más bajo
        y1 = min(oy for (_, oy, _, _) in ojos) - int(h * 0.05)
        y2 = max(oy + oh for (_, oy, _, oh) in ojos) + int(h * 0.05)
    else:
        # Si no, se usa la posición típica de los ojos en una cara (entre el 25 % y el 50 % de la altura)
        y1, y2 = y + int(h * 0.25), y + int(h * 0.50)
    cv2.rectangle(img, (x, y1), (x + w, y2), (0, 0, 0), -1)


def desenfocar_fondo(img, caras):
    """Al revés que el modo 2: todo desenfocado MENOS las caras."""
    alto, ancho = img.shape[:2]

    # Desenfoque rápido de la imagen entera: reducir → desenfocar → ampliar
    peq = cv2.resize(img, (ancho // 4, alto // 4))
    peq = cv2.GaussianBlur(peq, (0, 0), 5)
    fondo = cv2.resize(peq, (ancho, alto))

    # Máscara con una ELIPSE por cada cara (1 = nítido, 0 = desenfocado)
    mascara = np.zeros((alto, ancho), dtype=np.float32)
    for c in caras:
        centro = (c['x'] + c['w'] // 2, c['y'] + c['h'] // 2)
        ejes = (int(c['w'] * 0.75), int(c['h'] * 0.95))   # Algo más grande que la cara para incluir el pelo
        cv2.ellipse(mascara, centro, ejes, 0, 0, 360, 1.0, -1)
    mascara = cv2.GaussianBlur(mascara, (0, 0), 15)[..., None]   # Borde suave, sin corte brusco

    # Mezcla: original donde la máscara es 1, desenfocado donde es 0
    img[:] = (img * mascara + fondo * (1 - mascara)).astype(np.uint8)


# ---------------------------------------------------------------
# 6. MENÚ EN PANTALLA
# ---------------------------------------------------------------
def dibujar_menu(img, modo_actual, mostrar_recuadros):
    lineas = [(f'[{t}] {texto}', modo == modo_actual) for t, modo, texto in OPCIONES_MENU]
    lineas.append((f"[R] Recuadros: {'ON' if mostrar_recuadros else 'off'}", False))
    lineas.append(('[M] Ocultar menu   [ESC] Salir', False))

    # Fondo semitransparente detrás del menú
    alto_menu = 20 + 24 * len(lineas)
    panel = img[0:alto_menu, 0:330]
    negro = np.zeros_like(panel)
    img[0:alto_menu, 0:330] = cv2.addWeighted(panel, 0.4, negro, 0.6, 0)

    for i, (linea, seleccionada) in enumerate(lineas):
        color = (0, 255, 255) if seleccionada else (255, 255, 255)   # Amarillo = opción activa
        prefijo = '> ' if seleccionada else '  '
        cv2.putText(img, prefijo + linea, (8, 24 + i * 24), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, color, 1, cv2.LINE_AA)


# ---------------------------------------------------------------
# 7. PROGRAMA PRINCIPAL
# ---------------------------------------------------------------
cap = cv2.VideoCapture(0)  # En Windows, si tarda en abrir: cv2.VideoCapture(0, cv2.CAP_DSHOW)
cap.set(3, 640)
cap.set(4, 480)

caras = []                 # Caras que se están siguiendo
modo = 'deteccion'         # Modo inicial
mostrar_recuadros = True
mostrar_menu = True

while True:
    ret, img = cap.read()
    if not ret:
        print("No se pudo leer la cámara")
        break

    img = cv2.flip(img, 1)
    alto_img, ancho_img = img.shape[:2]

    gray = clahe.apply(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))

    # --- DETECCIÓN DE CARAS ---
    detecciones = faceCascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(80, 80))
    actualizar_seguimiento(caras, [tuple(d) for d in detecciones])

    # --- 1º se recogen las caras confirmadas (con sus ojos), SIN dibujar todavía ---
    confirmadas = []
    for cara in caras:
        if cara['aciertos'] < MIN_ACIERTOS_CARA:
            continue

        x, y, w, h = cara['box'].astype(int)
        x, y = max(0, x), max(0, y)
        w, h = min(w, ancho_img - x), min(h, alto_img - y)
        if w <= 0 or h <= 0:
            continue

        # Ojos: solo en la parte superior de la cara
        roi_gray = gray[y:y + int(h * 0.6), x:x + w]
        ojos_abs = []
        if roi_gray.size > 0:
            ojos_det = eyeCascade.detectMultiScale(roi_gray, scaleFactor=1.1, minNeighbors=8,
                                                   minSize=(max(10, w // 10), max(10, w // 10)))
            ojos_det = sorted([tuple(o) for o in ojos_det], key=lambda o: o[2] * o[3], reverse=True)[:2]
            actualizar_seguimiento(cara['ojos'], ojos_det)
            for ojo in cara['ojos']:
                if ojo['aciertos'] >= MIN_ACIERTOS_OJO:
                    ex, ey, ew, eh = ojo['box'].astype(int)
                    ojos_abs.append((x + ex, y + ey, ew, eh))   # Coordenadas de la imagen completa

        confirmadas.append({'x': x, 'y': y, 'w': w, 'h': h, 'ojos': ojos_abs})

    # --- 2º se aplica el efecto elegido en el menú ---
    if modo == 'fondo' and confirmadas:
        desenfocar_fondo(img, confirmadas)

    for c in confirmadas:
        x, y, w, h = c['x'], c['y'], c['w'], c['h']
        if modo == 'desenfocar':
            desenfocar_roi(img, x, y, w, h)
        elif modo == 'pixelar':
            pixelar_roi(img, x, y, w, h)
        elif modo == 'censurar':
            censurar_ojos(img, x, y, w, h, c['ojos'])

    # --- 3º se dibujan los recuadros ENCIMA del efecto (como en la diapositiva) ---
    if mostrar_recuadros:
        for c in confirmadas:
            x, y, w, h = c['x'], c['y'], c['w'], c['h']
            cv2.rectangle(img, (x, y), (x + w, y + h), (255, 0, 0), 2)
            if modo == 'deteccion':
                cv2.putText(img, 'Cara', (x, y - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 0), 2)
                for (ex, ey, ew, eh) in c['ojos']:
                    cv2.rectangle(img, (ex, ey), (ex + ew, ey + eh), (0, 255, 0), 2)

    if mostrar_menu:
        dibujar_menu(img, modo, mostrar_recuadros)

    cv2.imshow('video', img)

    # --- TECLADO ---
    k = cv2.waitKey(1) & 0xff
    if k == 27:                       # ESC
        break
    elif k in TECLA_A_MODO:           # 1-5: cambiar de modo
        modo = TECLA_A_MODO[k]
    elif k in (ord('r'), ord('R')):   # Mostrar/ocultar recuadros
        mostrar_recuadros = not mostrar_recuadros
    elif k in (ord('m'), ord('M')):   # Mostrar/ocultar menú
        mostrar_menu = not mostrar_menu

cap.release()
cv2.destroyAllWindows()