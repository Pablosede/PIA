import os
import time
import cv2

# ---------------------------------------------------------------
# CONFIGURACIÓN
# ---------------------------------------------------------------
CARPETA = "dataset"   # Carpeta donde se guardan las fotos
MAX_FOTOS = 200       # Máximo de fotos en total
INTERVALO = 0.3       # Segundos entre foto y foto (0.3 → 200 fotos en 1 minuto)
CUENTA_ATRAS = 3      # Segundos de espera después de pulsar ESPACIO (pon 0 para quitarla)

os.makedirs(CARPETA, exist_ok=True)

# Si ya había fotos de otra vez, sigue numerando desde ahí (no sobrescribe)
contador = len([f for f in os.listdir(CARPETA) if f.lower().endswith('.jpg')])

# ---------------------------------------------------------------
# CÁMARA
# ---------------------------------------------------------------
cap = cv2.VideoCapture(0)   # En Windows, si tarda en abrir: cv2.VideoCapture(0, cv2.CAP_DSHOW)
cap.set(3, 640)
cap.set(4, 480)

# Estados posibles: "espera" (no guarda), "cuenta" (cuenta atrás) y "grabando"
estado = "espera"
inicio_cuenta = 0
ultima_foto = 0

while contador < MAX_FOTOS:
    ret, frame = cap.read()
    if not ret:
        print("No se pudo leer la camara")
        break

    frame = cv2.flip(frame, 1)
    ahora = time.time()

    # Cuando termina la cuenta atrás, empieza a grabar
    if estado == "cuenta" and ahora - inicio_cuenta >= CUENTA_ATRAS:
        estado = "grabando"

    # --- GUARDAR: solo si estamos grabando y ha pasado el intervalo ---
    if estado == "grabando" and (ahora - ultima_foto) >= INTERVALO:
        nombre = os.path.join(CARPETA, f"foto_{contador:04d}.jpg")
        ok, buffer = cv2.imencode('.jpg', frame)   # Funciona aunque la ruta tenga tildes o ñ
        if ok:
            buffer.tofile(nombre)
            contador += 1
            ultima_foto = ahora

    # --- PANTALLA (sobre una copia: los textos no salen en las fotos) ---
    vista = frame.copy()

    if estado == "espera":
        cv2.putText(vista, "Pulsa ESPACIO para empezar", (110, 250), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
    elif estado == "cuenta":
        restante = CUENTA_ATRAS - (ahora - inicio_cuenta)
        cv2.putText(vista, str(int(restante) + 1), (280, 270), cv2.FONT_HERSHEY_SIMPLEX, 4, (0, 255, 255), 8)
    elif estado == "grabando":
        cv2.putText(vista, "GRABANDO", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        cv2.circle(vista, (620, 20), 10, (0, 0, 255), -1)          # Punto rojo de REC
        if (ahora - ultima_foto) < 0.08:                            # Destello al hacer cada foto
            cv2.rectangle(vista, (0, 0), (639, 479), (255, 255, 255), 8)

    cv2.putText(vista, f"Fotos: {contador}/{MAX_FOTOS}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.putText(vista, "[ESPACIO] empezar/pausar  [ESC] salir", (10, 470), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
    cv2.imshow("Captura dataset", vista)

    # --- TECLADO ---
    k = cv2.waitKey(1) & 0xff
    if k == 27:                       # ESC → salir
        break
    elif k == 32:                     # ESPACIO
        if estado == "espera":        # En pausa → empieza la cuenta atrás
            estado = "cuenta"
            inicio_cuenta = ahora
        else:                         # Contando o grabando → vuelve a pausa
            estado = "espera"

cap.release()
cv2.destroyAllWindows()
print(f"Terminado: {contador} fotos guardadas en la carpeta '{CARPETA}'")