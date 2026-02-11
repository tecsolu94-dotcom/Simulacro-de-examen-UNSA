from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User
from decimal import Decimal
from .models import Area, Pregunta, MatrizPeso, Intento, RespuestaDetalle
from django.http import HttpResponse
from django.utils import timezone # <--- AGREGA ESTO ARRIBA
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
import io
from .forms import RegistroUsuarioForm
from .utils import generar_pdf_diagnostico
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from django.utils.timezone import localtime
import matplotlib
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required # <--- El candado
from datetime import timedelta
from django.utils.dateparse import parse_datetime # Para leer la fecha de la sesión
import qrcode
from .models import Alternativa
from django.http import HttpResponse
matplotlib.use('Agg')

# 1. PANTALLA DE INICIO (Esta déjala igual)
def inicio(request):
    areas = Area.objects.all()
    return render(request, 'simulacro/inicio.html', {'areas': areas})
def registro(request):
    if request.method == 'POST':
        # Usamos TU formulario nuevo en vez de UserCreationForm
        form = RegistroUsuarioForm(request.POST)
        if form.is_valid():
            usuario = form.save()
            login(request, usuario)
            return redirect('inicio')
    else:
        # Aquí también
        form = RegistroUsuarioForm()
    return render(request, 'simulacro/registro.html', {'form': form})

# 2. LOGICA DEL EXAMEN Y CALIFICACIÓN
@login_required
def realizar_examen(request, area_id):
    area_seleccionada = get_object_or_404(Area, id=area_id)
    hoy = timezone.localtime(timezone.now()).date()

    # --- LOGICA DE RECUPERACIÓN ---
    intento_hoy = Intento.objects.filter(
        estudiante=request.user,
        area=area_seleccionada,
        fecha_inicio__date=hoy
    ).first()

    # BLOQUEO Y REDIRECCIÓN INTELIGENTE
    if intento_hoy:
        if request.method == 'GET':
            return render(request, 'simulacro/limite_alcanzado.html', {'intento_id': intento_hoy.id})
        elif request.method == 'POST':
            return redirect('ver_resultado', intento_id=intento_hoy.id)

    # ---------------------------------------------------------
    # LÓGICA DEL CRONÓMETRO (150 Minutos / 2h 30m)
    duracion_examen = timedelta(minutes=150)
    clave_inicio = f'inicio_examen_{area_id}_{hoy}'
    # ---------------------------------------------------------

# ---------------------------------------------------------
    # PARTE B: PROCESAR EL EXAMEN (POST)
    # ---------------------------------------------------------
    if request.method == 'POST':
        puntaje_total = Decimal('0.0000000')
        
        # --- AQUÍ ESTÁ EL CAMBIO QUE PEDISTE ---
        # Si es Extraordinario, NO hay penalidad (0.00).
        # Si es otro (Ingenierías, etc.), se mantiene tu penalidad de 0.102.
        if area_seleccionada.nombre == 'EXT':
             penalidad = Decimal('0.00') 
        else:
             penalidad = Decimal('0.102')

        nuevo_intento = Intento.objects.create(
            estudiante=request.user,
            area=area_seleccionada
        )

        # Iteramos sobre los datos del POST
        for key, value in request.POST.items():
            if key.startswith('pregunta_'):
                # Obtenemos el ID de la pregunta desde el nombre del input (ej: pregunta_45)
                pregunta_id = int(key.split('_')[1])
                pregunta = Pregunta.objects.get(id=pregunta_id)

                # El 'value' ahora es el ID de la alternativa seleccionada (ej: "102")
                alternativa_id = value

                # Buscamos el peso de la pregunta
                try:
                    peso_obj = MatrizPeso.objects.get(area=area_seleccionada, asignatura=pregunta.asignatura)
                    peso_pregunta = peso_obj.peso_pregunta
                except MatrizPeso.DoesNotExist:
                    peso_pregunta = Decimal('0')

                es_correcta = False
                texto_opcion = ""

                # --- CORRECCIÓN AQUÍ: Buscamos la alternativa en la base de datos ---
                if alternativa_id:
                    try:
                        alternativa_seleccionada = Alternativa.objects.get(id=int(alternativa_id))
                        es_correcta = alternativa_seleccionada.es_correcta
                        # Guardamos el texto para el reporte (o "Imagen" si no tiene texto)
                        texto_opcion = alternativa_seleccionada.texto if alternativa_seleccionada.texto else "Imagen"
                    except (Alternativa.DoesNotExist, ValueError):
                        # Si manipulan el HTML o envían algo raro
                        pass

                # Calculamos puntaje
                if es_correcta:
                    puntaje_total += peso_pregunta
                else:
                    puntaje_total -= penalidad

                # Guardamos el detalle
                RespuestaDetalle.objects.create(
                    intento=nuevo_intento,
                    pregunta=pregunta,
                    opcion_marcada=texto_opcion, # Guardamos el texto de la alternativa seleccionada
                    es_correcta=es_correcta
                )

        nuevo_intento.puntaje_final = puntaje_total
        nuevo_intento.save()

        # --- LIMPIEZA DEL CRONÓMETRO ---
        if clave_inicio in request.session:
            del request.session[clave_inicio]

        return redirect('ver_resultado', intento_id=nuevo_intento.id)

    # --- PARTE C: Si el alumno recién entra o actualiza (GET) ---
    if clave_inicio not in request.session:
        request.session[clave_inicio] = timezone.now().isoformat()

    inicio_str = request.session[clave_inicio]
    hora_inicio = parse_datetime(inicio_str)

    if not hora_inicio:
        hora_inicio = timezone.now()

    hora_fin = hora_inicio + duracion_examen
    tiempo_restante = hora_fin - timezone.now()
    segundos_restantes = int(tiempo_restante.total_seconds())

    if segundos_restantes <= 0:
        segundos_restantes = 0

    configuraciones = MatrizPeso.objects.filter(area=area_seleccionada)
    preguntas_examen = []

    for config in configuraciones:
        # Nota: Esto trae preguntas aleatorias CADA VEZ que refresca si no tienes cuidado.
        # Para producción, deberías guardar las preguntas asignadas al intento o usar la sesión.
        # Por ahora lo dejamos como está en tu lógica original.
        preguntas = Pregunta.objects.filter(asignatura=config.asignatura).order_by('?')[:config.cantidad_preguntas]
        preguntas_examen.extend(preguntas)

    contexto = {
        'area': area_seleccionada,
        'preguntas': preguntas_examen,
        'segundos_restantes': segundos_restantes
    }
    return render(request, 'simulacro/examen.html', contexto)
@login_required
def procesar_pago(request, intento_id):
    # Solo verificamos que el intento sea de este usuario
    intento = get_object_or_404(Intento, id=intento_id, estudiante=request.user)

    # En lugar de activar el pago automáticamente, mostramos la página con el QR
    return render(request, 'simulacro/pagar.html', {'intento': intento})
# 3. GENERADOR DE REPORTE PDF (EL PRODUCTO PREMIUM)
@login_required
def generar_reporte_pdf(request, intento_id):
    # 1. Obtener datos (AQUÍ DEFINES LA VARIABLE 'intento_actual')
    intento_actual = get_object_or_404(Intento, id=intento_id)

    # 2. Candado de Dueño (Privacidad)
    # CORRECCIÓN: Usamos 'intento_actual', NO 'Intento'
    if intento_actual.estudiante != request.user and not request.user.is_superuser:
        return redirect('inicio')

    # 3. CANDADO DE PAGO (Negocio)
    # CORRECCIÓN: Verificamos si ESTE intento específico está pagado
    # Agregué 'and not request.user.is_superuser' para que tú (admin) puedas descargarlo sin pagar para probar.
    if not intento_actual.pagado_reporte and not request.user.is_superuser:
        # CORRECCIÓN: Usamos el ID de la variable, no de la clase
        return redirect('procesar_pago', intento_id=intento_actual.id)

    # 4. Llamar a la función utilitaria
    pdf_buffer = generar_pdf_diagnostico(intento_actual)

    # 5. Devolver la respuesta HTTP
    response = HttpResponse(pdf_buffer, content_type='application/pdf')
    # Opcional: Esto hace que se descargue con nombre bonito en vez de abrirse
    response['Content-Disposition'] = f'attachment; filename="Reporte_Harper_{intento_actual.id}.pdf"'
    return response
@login_required
def ver_resultado(request, intento_id):
    # Busca el intento y asegura que sea del usuario logueado
    intento = get_object_or_404(Intento, id=intento_id, estudiante=request.user)
    # Si el usuario NO es el dueño del examen Y tampoco es un administrador
    if intento.estudiante != request.user and not request.user.is_superuser:
        # Lo botamos al inicio o mostramos error
        return render(request, 'simulacro/acceso_denegado.html') # O return redirect('inicio')
    return render(request, 'simulacro/resultado.html', {'intento': intento})
def ver_ranking(request):
    # 1. Capturamos si el usuario quiere filtrar por área (ej: ?area=1)
    area_id = request.GET.get('area')

    # 2. Traemos TODOS los intentos (Ya no ponemos [:10])
    # Agregamos 'area' al select_related para optimizar la base de datos
    ranking = Intento.objects.select_related(
        'estudiante',
        'estudiante__perfil',
        'area'
    ).order_by('-puntaje_final')

    # 3. Si hay un filtro seleccionado, aplicamos el filtro
    if area_id:
        ranking = ranking.filter(area_id=area_id)

    # 4. Traemos las áreas para dibujar los botones de filtro en el HTML
    areas = Area.objects.all()

    context = {
        'ranking': ranking,
        'areas': areas,
        'area_actual': int(area_id) if area_id else None
    }

    return render(request, 'simulacro/ranking.html', context)
@login_required
def generar_qr_resultado(request, intento_id):
    # 1. Buscamos el examen
    intento = get_object_or_404(Intento, id=intento_id)

    # 2. Preparamos el puntaje (Redondeado a 4 decimales para que se vea bien)
    puntaje = round(intento.puntaje_final, 4)
    alumno = intento.estudiante.username

    # 3. Armamos el mensaje de VENTA
    numero_academia = "51916948025"
    mensaje = f"Hola, saqué {puntaje} en el simulacro y quiero informes sobre el descuento.Mi usuario es: {alumno}"

    # Enlace de WhatsApp
    whatsapp_url = f"https://wa.me/{numero_academia}?text={mensaje}"

    # 4. Generamos la imagen
    qr = qrcode.QRCode(box_size=10, border=4)
    qr.add_data(whatsapp_url)
    qr.make(fit=True)

    img = qr.make_image(fill='black', back_color='white')

    # 5. Entregamos la imagen
    response = HttpResponse(content_type="image/png")
    img.save(response, "PNG")
    return response
@login_required
def generar_qr_whatsapp(request, intento_id):
    # --- ESTA ES LA FUNCIÓN QUE TE FALTA PARA EL PAGO ---
    intento = get_object_or_404(Intento, id=intento_id)
    alumno = intento.estudiante.username

    # Tu número para pagos
    numero = "51916948025"
    mensaje = f"Hola, ya realicé el pago del simulacro. Mi usuario es: {alumno}"

    whatsapp_url = f"https://wa.me/{numero}?text={mensaje}"

    qr = qrcode.QRCode(box_size=10, border=5)
    qr.add_data(whatsapp_url)
    qr.make(fit=True)
    img = qr.make_image(fill='black', back_color='white')

    response = HttpResponse(content_type="image/png")
    img.save(response, "PNG")
    return response
