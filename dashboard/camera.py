"""
camera.py  —  Sistema de conteo inteligente FEIRNNR / UNL
================================================================
Cámara:   IP Hikvision, vista CENITAL (desde arriba)
Línea:    Diagonal, esquina sup-izq (0,0) → esquina inf-der (1280,720)
ENTRADA:  objeto cruza de DERECHA a IZQUIERDA  (lado + → lado -)
SALIDA:   objeto cruza de IZQUIERDA a DERECHA  (lado - → lado +)
================================================================
"""

import cv2
import time
import threading
from datetime import time as hora
from math import hypot
import numpy as np
from ultralytics import YOLO

# ──────────────────────────────────────────────────────────────
# CONFIGURACIÓN
# ──────────────────────────────────────────────────────────────

RTSP_URL   = "rtsp://admin:%40dmin6767@10.10.7.9:554/Streaming/Channels/102"
MODELO     = "yolov8n.pt"
CLASES     = [0, 2]           # 0=persona, 2=auto
IMGSZ      = 320
JPEG_Q     = 70               # calidad JPEG original del stream MJPEG
FRAME_SKIP = 3                # inferencia 1 de cada 3 frames; el video sigue continuo
FRAMES_TTL = 30               # ~3 s a 30 fps considerando solo las inferencias
HORA_INICIO = hora(6, 0)
HORA_FIN = hora(22, 0)

# Línea diagonal completa
P1 = (0, 360)                 # borde izquierdo, mitad vertical
P2 = (1279, 360)              # borde derecho, mitad vertical

# Margen perpendicular que evita falsos cambios de lado por jitter del bbox.
MARGEN_LINEA_PX = 8
LONGITUD_LINEA = hypot(P2[0] - P1[0], P2[1] - P1[1])

# Colores BGR
COLOR_LINEA   = (0, 255, 255)
COLOR_PERSONA = (0, 220, 0)
COLOR_AUTO    = (30, 100, 230)
COLOR_CENTRO  = (0, 0, 255)
COLOR_TEXTO   = (255, 255, 255)

NOMBRE_CLASE  = {0: "Persona", 2: "Auto"}
COLOR_CLASE   = {0: COLOR_PERSONA, 2: COLOR_AUTO}


def _horario_conteo_activo() -> bool:
    """Indica si la jornada de conteo está activa en horario de Ecuador."""
    from django.utils import timezone

    hora_actual = timezone.localtime().time()
    return HORA_INICIO <= hora_actual < HORA_FIN


def _frame_fuera_de_horario():
    """Genera un frame informativo cuando la jornada de conteo está cerrada."""
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    mensaje = "Conteo activo de 06:00 a 22:00"
    cv2.putText(
        frame, mensaje, (330, 360), cv2.FONT_HERSHEY_SIMPLEX,
        1.1, COLOR_TEXTO, 2, cv2.LINE_AA,
    )
    return frame

# ──────────────────────────────────────────────────────────────
# CARGA DEL MODELO  (una sola vez al importar el módulo)
# ──────────────────────────────────────────────────────────────

model = YOLO(MODELO)


# ──────────────────────────────────────────────────────────────
# GEOMETRÍA DE LA LÍNEA
# ──────────────────────────────────────────────────────────────

def signo_lado(cx: int, cy: int) -> float:
    """
    Devuelve el producto vectorial del punto (cx, cy)
    respecto a la línea P1→P2.

    Resultado > 0  →  el punto está a la DERECHA de la línea
    Resultado < 0  →  el punto está a la IZQUIERDA de la línea

    Derivación:
        vector línea  : v = P2 - P1 = (dx, dy)
        vector punto  : w = (cx-x1, cy-y1)
        producto cruz : v × w = dx*(cy-y1) - dy*(cx-x1)

    Para la diagonal (0,0)→(1280,720):
        dx=1280, dy=720
        → dx*(cy-0) - dy*(cx-0)  =  1280*cy - 720*cx
    """
    x1, y1 = P1
    x2, y2 = P2
    return float((x2 - x1) * (cy - y1) - (y2 - y1) * (cx - x1))


def lado_estable(cx: int, cy: int) -> int:
    """Devuelve 1, -1 o 0 según el lado estable del centro respecto a la línea."""
    distancia_firmada = signo_lado(cx, cy) / LONGITUD_LINEA
    if distancia_firmada > MARGEN_LINEA_PX:
        return 1
    if distancia_firmada < -MARGEN_LINEA_PX:
        return -1
    return 0


# ──────────────────────────────────────────────────────────────
# BASE DE DATOS
# ──────────────────────────────────────────────────────────────

def _guardar(cls_id: int, direccion: str) -> bool:
    if not _horario_conteo_activo():
        return False

    """
    Guarda un evento de cruce en PostgreSQL.
    Cierra conexiones viejas antes de operar
    (gen_frames corre en un hilo de larga duración).
    """
    try:
        from django.db import close_old_connections, transaction
        from django.utils import timezone
        close_old_connections()
        from dashboard.models import ConteoDiario

        campos = dict(
            personas_entrada=0,
            personas_salida=0,
            autos_entrada=0,
            autos_salida=0,
        )

        if   cls_id == 0 and direccion == "entrada":
            campos["personas_entrada"] = 1
        elif cls_id == 0 and direccion == "salida":
            campos["personas_salida"]  = 1
        elif cls_id == 2 and direccion == "entrada":
            campos["autos_entrada"]    = 1
        elif cls_id == 2 and direccion == "salida":
            campos["autos_salida"]     = 1

        with transaction.atomic():
            conteo, creado = ConteoDiario.objects.select_for_update().get_or_create(
                fecha=timezone.localdate(),
                defaults=campos,
            )
            if not creado:
                conteo.personas_entrada += campos["personas_entrada"]
                conteo.personas_salida += campos["personas_salida"]
                conteo.autos_entrada += campos["autos_entrada"]
                conteo.autos_salida += campos["autos_salida"]
                conteo.save(
                    update_fields=[
                        "personas_entrada",
                        "personas_salida",
                        "autos_entrada",
                        "autos_salida",
                        "actualizado_en",
                    ]
                )
        print(f"  [BD] guardado: {campos}")
        return True

    except Exception as exc:
        print(f"  [BD ERROR] {exc}")
        return False


# ──────────────────────────────────────────────────────────────
# ESTADO DE TRACKING  (variables de módulo, una instancia)
# ──────────────────────────────────────────────────────────────

# ultimo_lado[id]  → último valor float de signo_lado para ese ID
ultimo_lado: dict[int, int] = {}

# Cada ID puede registrar un único evento durante la ejecución actual.
# Se conserva aunque el ID deje de verse para impedir duplicados por jitter,
# oclusiones o la reaparición del mismo tracker ID.
ids_contados: set[int] = set()

# ausente[id]  → cuántos frames lleva sin aparecer
ausente: dict[int, int] = {}
_fecha_ultima_jornada_cerrada = None
_fecha_jornada_iniciada = None


def _cerrar_conteo_diario() -> None:
    """Marca como finalizado el resumen de la jornada cuando pasan las 22:00."""
    global _fecha_ultima_jornada_cerrada

    from django.db import close_old_connections
    from django.utils import timezone
    from dashboard.models import ConteoDiario

    fecha_actual = timezone.localdate()
    if (
        timezone.localtime().time() >= HORA_FIN
        and _fecha_ultima_jornada_cerrada != fecha_actual
    ):
        close_old_connections()
        ConteoDiario.objects.filter(
            fecha=fecha_actual,
            finalizado=False,
        ).update(finalizado=True)
        _fecha_ultima_jornada_cerrada = fecha_actual


def _iniciar_jornada_diaria() -> None:
    """Crea la fila diaria en cero al iniciar la jornada, aun sin cruces."""
    global _fecha_jornada_iniciada

    from django.db import close_old_connections
    from django.utils import timezone
    from dashboard.models import ConteoDiario

    fecha_actual = timezone.localdate()
    if _fecha_jornada_iniciada != fecha_actual:
        close_old_connections()
        ConteoDiario.objects.get_or_create(fecha=fecha_actual)
        _fecha_jornada_iniciada = fecha_actual


def _limpiar_ids(ids_visibles: set) -> None:
    """
    Incrementa el contador de ausencia para IDs no vistos.
    Cuando supera FRAMES_TTL, olvida el lado anterior. El ID se conserva en
    ids_contados para no duplicar ningún evento ya registrado.
    """
    for tid in list(ausente):
        if tid in ids_visibles:
            ausente[tid] = 0
        else:
            ausente[tid] += 1
            if ausente[tid] > FRAMES_TTL:
                ultimo_lado.pop(tid, None)
                ausente.pop(tid, None)


# ──────────────────────────────────────────────────────────────
# DIBUJO
# ──────────────────────────────────────────────────────────────

def _dibujar_objeto(frame, x1, y1, x2, y2, cx, cy, cls, tid):
    color  = COLOR_CLASE.get(cls, (200, 200, 200))
    nombre = NOMBRE_CLASE.get(cls, "?")

    # Bounding box
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

    # Etiqueta:  "Persona #3"  /  "Auto #7"
    etiqueta = f"{nombre} #{tid}"
    (tw, th), _ = cv2.getTextSize(
        etiqueta, cv2.FONT_HERSHEY_SIMPLEX, 0.65, 2
    )
    # Fondo semitransparente para la etiqueta
    cv2.rectangle(
        frame,
        (x1, y1 - th - 12),
        (x1 + tw + 6, y1),
        color, -1
    )
    cv2.putText(
        frame, etiqueta,
        (x1 + 3, y1 - 6),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65, COLOR_TEXTO, 2, cv2.LINE_AA,
    )

    # Punto central
    cv2.circle(frame, (cx, cy), 5, COLOR_CENTRO, -1)


def _dibujar_linea(frame) -> None:
    cv2.line(frame, P1, P2, COLOR_LINEA, 3, cv2.LINE_AA)
    cv2.circle(frame, P1, 7, COLOR_LINEA, -1)
    cv2.circle(frame, P2, 7, COLOR_LINEA, -1)


# ──────────────────────────────────────────────────────────────
# GENERADOR MJPEG
# ──────────────────────────────────────────────────────────────

def _generar_frames_local():
    """
    Generador infinito que produce frames MJPEG.
    Se llama desde views.py → StreamingHttpResponse.
    """

    # La conexión a la cámara se abre AQUÍ, no al importar el módulo,
    # para no bloquear manage.py migrate / runserver.
    cap = None

    n_frame = 0
    # Se reutilizan en los frames omitidos para no ocultar cajas, IDs y centros.
    objetos_anteriores: list[tuple[int, int, int, int, int, int, int, int]] = []

    while True:
        if not _horario_conteo_activo():
            _cerrar_conteo_diario()
            if cap is not None:
                cap.release()
                cap = None

            ok, buf = cv2.imencode(
                ".jpg",
                _frame_fuera_de_horario(),
                [cv2.IMWRITE_JPEG_QUALITY, JPEG_Q],
            )
            if ok:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + buf.tobytes()
                    + b"\r\n"
                )
            time.sleep(1)
            continue

        _iniciar_jornada_diaria()

        if cap is None:
            cap = cv2.VideoCapture(RTSP_URL)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        ret, frame = cap.read()

        # ── Reconexión automática ───────────────────────────
        if not ret:
            print("[CAMARA] Sin señal, reconectando en 2 s...")
            time.sleep(2)
            cap.release()
            cap = cv2.VideoCapture(RTSP_URL)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            continue

        frame = cv2.resize(frame, (1280, 720))
        n_frame += 1

        # ── Frames intermedios: emitir sin procesar ─────────
        if n_frame % FRAME_SKIP != 0:
            vista = frame.copy()
            _dibujar_linea(vista)
            for objeto in objetos_anteriores:
                _dibujar_objeto(vista, *objeto)
            ok, buf = cv2.imencode(
                ".jpg", vista, [cv2.IMWRITE_JPEG_QUALITY, JPEG_Q]
            )
            if ok:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + buf.tobytes()
                    + b"\r\n"
                )
            continue

        # ── Inferencia + tracking ───────────────────────────
        results = model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            classes=CLASES,
            imgsz=IMGSZ,
            verbose=False,
        )

        annotated = frame.copy()
        _dibujar_linea(annotated)

        ids_visibles: set[int] = set()
        objetos_actuales: list[tuple[int, int, int, int, int, int, int, int]] = []

        if results[0].boxes is not None:
            for box in results[0].boxes:

                # Ignorar detecciones sin ID de tracking
                if box.id is None:
                    continue

                tid = int(box.id)
                cls = int(box.cls)

                if cls not in CLASES:
                    continue

                x1, y1, x2, y2 = map(int, box.xyxy[0])
                cx = (x1 + x2) // 2
                cy = (y1 + y2) // 2

                lado_ahora = lado_estable(cx, cy)
                ids_visibles.add(tid)

                # ── Detección de cruce ──────────────────────
                if lado_ahora and tid in ultimo_lado and tid not in ids_contados:
                    lado_antes = ultimo_lado[tid]

                    # Solo procesar si el objeto está claramente
                    # de un lado (evita ruido justo sobre la línea)
                    if abs(lado_antes) > 1e-3 and abs(lado_ahora) > 1e-3:

                        if lado_antes < 0 and lado_ahora > 0:
                            # Derecha → Izquierda  =  ENTRADA
                            print(f"[CRUCE] {NOMBRE_CLASE[cls]} #{tid}  →  ENTRADA")
                            if _guardar(cls, "entrada"):
                                ids_contados.add(tid)

                        elif lado_antes > 0 and lado_ahora < 0:
                            # Izquierda → Derecha  =  SALIDA
                            print(f"[CRUCE] {NOMBRE_CLASE[cls]} #{tid}  →  SALIDA")
                            if _guardar(cls, "salida"):
                                ids_contados.add(tid)

                # Actualizar lado conocido (siempre, incluso en el primer frame)
                if lado_ahora:
                    ultimo_lado[tid] = lado_ahora
                ausente[tid] = 0

                # ── Dibujo ──────────────────────────────────
                objeto = (x1, y1, x2, y2, cx, cy, cls, tid)
                objetos_actuales.append(objeto)
                _dibujar_objeto(annotated, *objeto)

        # Limpiar IDs que llevan demasiado tiempo fuera
        _limpiar_ids(ids_visibles)
        objetos_anteriores = objetos_actuales

        # ── Codificar y emitir ──────────────────────────────
        ok, buf = cv2.imencode(
            ".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, JPEG_Q]
        )
        if ok:
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n"
                + buf.tobytes()
                + b"\r\n"
            )


# Un solo proceso lee RTSP y ejecuta YOLO. Los clientes del dashboard consumen
# el JPEG más reciente sin crear nuevas conexiones a la cámara ni trackers.
_condicion_stream = threading.Condition()
_hilo_procesador = None
_jpeg_actual = None
_version_frame = 0


def _publicar_frame(paquete_mjpeg: bytes) -> None:
    """Publica únicamente el JPEG contenido en un paquete MJPEG."""
    global _jpeg_actual, _version_frame

    _, jpeg = paquete_mjpeg.split(b"\r\n\r\n", 1)
    jpeg = jpeg[:-2]

    with _condicion_stream:
        _jpeg_actual = jpeg
        _version_frame += 1
        _condicion_stream.notify_all()


def _procesar_stream_compartido() -> None:
    """Mantiene una única conexión RTSP y reinicia el ciclo si ocurre un error."""
    while True:
        try:
            for paquete_mjpeg in _generar_frames_local():
                _publicar_frame(paquete_mjpeg)
        except Exception as exc:
            print(f"[STREAM ERROR] {exc}. Reintentando en 2 s...")
            time.sleep(2)


def _iniciar_procesador() -> None:
    global _hilo_procesador

    with _condicion_stream:
        if _hilo_procesador is not None and _hilo_procesador.is_alive():
            return

        _hilo_procesador = threading.Thread(
            target=_procesar_stream_compartido,
            name="procesador-camara-feirnnr",
            daemon=True,
        )
        _hilo_procesador.start()


def gen_frames():
    """
    Generador MJPEG para cada cliente. No procesa video: entrega el último
    frame producido por el único hilo compartido de cámara y tracking.
    """
    _iniciar_procesador()
    ultima_version = -1

    while True:
        with _condicion_stream:
            _condicion_stream.wait_for(
                lambda: _jpeg_actual is not None
                and _version_frame != ultima_version,
                timeout=5,
            )

            if _jpeg_actual is None or _version_frame == ultima_version:
                continue

            jpeg = _jpeg_actual
            ultima_version = _version_frame

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + jpeg
            + b"\r\n"
        )
