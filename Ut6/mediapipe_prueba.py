import os
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"
os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"

import time
from pathlib import Path

import cv2
import mediapipe as mp

BaseOptions = mp.tasks.BaseOptions
GestureRecognizer = mp.tasks.vision.GestureRecognizer
GestureRecognizerOptions = mp.tasks.vision.GestureRecognizerOptions
VisionRunningMode = mp.tasks.vision.RunningMode

MODEL_PATH = Path(__file__).resolve().parent / "gesture_recognizer.task"

# Conexiones entre los 21 puntos de la mano (las mismas que usa MediaPipe)
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),          # pulgar
    (0, 5), (5, 6), (6, 7), (7, 8),          # índice
    (9, 10), (10, 11), (11, 12),             # corazón
    (13, 14), (14, 15), (15, 16),            # anular
    (0, 17), (17, 18), (18, 19), (19, 20),   # meñique
    (5, 9), (9, 13), (13, 17),               # palma
]

ultimo_resultado = None


def on_result(result, output_image: mp.Image, timestamp_ms: int):
    global ultimo_resultado
    ultimo_resultado = result


def dibujar_mano(frame, landmarks):
    """Dibuja los 21 puntos y sus conexiones sobre el frame."""
    alto, ancho = frame.shape[:2]
    # Los landmarks vienen normalizados (0-1): se pasan a píxeles
    puntos = [(int(lm.x * ancho), int(lm.y * alto)) for lm in landmarks]

    for a, b in HAND_CONNECTIONS:
        cv2.line(frame, puntos[a], puntos[b], (255, 255, 255), 2)

    for i, (x, y) in enumerate(puntos):
        color = (0, 0, 255) if i in (4, 8, 12, 16, 20) else (0, 255, 0)  # puntas en rojo
        cv2.circle(frame, (x, y), 5, color, -1)
        cv2.circle(frame, (x, y), 5, (0, 0, 0), 1)  # borde negro


def corregir_mano(etiqueta):
    """Invierte Left/Right porque la imagen está volteada (efecto espejo)."""
    return "Right" if etiqueta == "Left" else "Left"

options = GestureRecognizerOptions(
    base_options=BaseOptions(model_asset_path=str(MODEL_PATH)),
    running_mode=VisionRunningMode.LIVE_STREAM,
    num_hands=2,
    result_callback=on_result,
)

cap = cv2.VideoCapture(0)
if not cap.isOpened():
    raise RuntimeError("No se pudo abrir la cámara")

inicio = time.monotonic()
ultimo_ts = -1

with GestureRecognizer.create_from_options(options) as recognizer:
    while True:
        ok, frame_bgr = cap.read()
        if not ok:
            print("No se pudo leer de la cámara")
            break

        frame_bgr = cv2.flip(frame_bgr, 1)
        rgb_frame = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

        timestamp_ms = int((time.monotonic() - inicio) * 1000)
        if timestamp_ms <= ultimo_ts:
            timestamp_ms = ultimo_ts + 1
        ultimo_ts = timestamp_ms

        recognizer.recognize_async(mp_image, timestamp_ms)

        if ultimo_resultado is not None:
            # Dibujar el esqueleto de cada mano
            for landmarks in ultimo_resultado.hand_landmarks:
                dibujar_mano(frame_bgr, landmarks)

            # Escribir el gesto de cada mano
            for i, gestos in enumerate(ultimo_resultado.gestures):
                if gestos:
                    mano = corregir_mano(ultimo_resultado.handedness[i][0].category_name)
                    g = gestos[0]
                    texto = f"{mano}: {g.category_name} ({g.score:.2f})"
                    cv2.putText(frame_bgr, texto, (10, 40 + i * 40),
                                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

        cv2.imshow("Reconocimiento de gestos (q para salir)", frame_bgr)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

cap.release()
cv2.destroyAllWindows()