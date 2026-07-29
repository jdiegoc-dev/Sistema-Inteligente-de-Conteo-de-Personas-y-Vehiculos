import csv

from django.db.models import Sum
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import render

from dashboard.models import ConteoDiario
from .camera import gen_frames


def _totales_acumulados():
    """Obtiene los totales acumulados de los resúmenes diarios."""
    data = ConteoDiario.objects.aggregate(
        personas_entrada=Sum('personas_entrada'),
        personas_salida=Sum('personas_salida'),
        autos_entrada=Sum('autos_entrada'),
        autos_salida=Sum('autos_salida'),
    )
    return {
        'personas_entrada': data['personas_entrada'] or 0,
        'personas_salida': data['personas_salida'] or 0,
        'autos_entrada': data['autos_entrada'] or 0,
        'autos_salida': data['autos_salida'] or 0,
    }


def index(request):
    """Dashboard principal con los conteos acumulados."""
    data = _totales_acumulados()
    context = {
        'total_personas_entrada': data['personas_entrada'],
        'total_personas_salida': data['personas_salida'],
        'total_autos_entrada': data['autos_entrada'],
        'total_autos_salida': data['autos_salida'],
    }
    return render(request, 'dashboard/index.html', context)


def estadisticas_json(request):
    """Endpoint JSON para actualizar los totales sin recargar el video."""
    return JsonResponse(_totales_acumulados())


def descargar_csv(request):
    """Descarga los resúmenes diarios almacenados en PostgreSQL."""
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = (
        'attachment; filename="conteos_diarios_feirnnr.csv"'
    )
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow([
        'Fecha',
        'Personas entrada',
        'Personas salida',
        'Autos entrada',
        'Autos salida',
        'Finalizado',
    ])

    for conteo in ConteoDiario.objects.all():
        writer.writerow([
            conteo.fecha.isoformat(),
            conteo.personas_entrada,
            conteo.personas_salida,
            conteo.autos_entrada,
            conteo.autos_salida,
            'Sí' if conteo.finalizado else 'No',
        ])
    return response


def video_feed(request):
    """Endpoint MJPEG del stream en vivo de la cámara IP."""
    return StreamingHttpResponse(
        gen_frames(),
        content_type='multipart/x-mixed-replace; boundary=frame',
    )
