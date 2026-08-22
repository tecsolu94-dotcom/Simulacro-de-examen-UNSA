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
from django.http import FileResponse
from .models import Alternativa
from django.core.files.base import ContentFile
import random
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

        # Si es Extraordinario, NO hay penalidad (0.00).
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
                try:
                    pregunta_id = int(key.split('_')[1])
                    
                    # 🛡️ BLINDAJE 1: Usamos .filter().first() para evitar caídas si la pregunta no existe
                    pregunta = Pregunta.objects.filter(id=pregunta_id).first()
                    if not pregunta:
                        continue # Si hay un error, salta a la siguiente sin explotar

                    alternativa_id = value
                    
                    # 🛡️ BLINDAJE 2: Evitamos el temido 'MultipleObjectsReturned'
                    peso_obj = MatrizPeso.objects.filter(area=area_seleccionada, asignatura=pregunta.asignatura).first()
                    peso_pregunta = peso_obj.peso_pregunta if peso_obj else Decimal('0')

                    es_correcta = False
                    texto_opcion = "Imagen"

                    if alternativa_id:
                        alternativa_seleccionada = Alternativa.objects.filter(id=int(alternativa_id)).first()
                        if alternativa_seleccionada:
                            es_correcta = alternativa_seleccionada.es_correcta
                            texto_opcion = alternativa_seleccionada.texto if alternativa_seleccionada.texto else "Imagen"

                    # Calculamos puntaje
                    if es_correcta:
                        puntaje_total += peso_pregunta
                    else:
                        puntaje_total -= penalidad

                    # Guardamos el detalle
                    RespuestaDetalle.objects.create(
                        intento=nuevo_intento,
                        pregunta=pregunta,
                        opcion_marcada=texto_opcion,
                        es_correcta=es_correcta
                    )
                except Exception as e:
                    # 🛡️ BLINDAJE 3: Si un solo ejercicio falla, lo ignora y procesa el resto
                    print(f"Error procesando una pregunta: {e}")
                    continue

        # --- 🚀 LA SOLUCIÓN MAGISTRAL A TUS 2 PROBLEMAS ---
        nuevo_intento.fecha_fin = timezone.now()  # ¡Esto arregla que la fecha saliera vacía!
        nuevo_intento.puntaje_final = puntaje_total # ¡Esto asegura que siempre se guarde la nota!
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

    # Definimos qué etiqueta queremos usar para este examen
    ETIQUETA_ACTUAL = 'SIMULACRO_1'  # <--- CAMBIA ESTO PARA CADA EXAMEN NUEVO

    for config in configuraciones:
        # AHORA FILTRAMOS TAMBIÉN POR LA ETIQUETA:
        preguntas = Pregunta.objects.filter(
            asignatura=config.asignatura,
            etiqueta=ETIQUETA_ACTUAL  # <--- El filtro mágico
        ).order_by('?')[:config.cantidad_preguntas]

        preguntas_examen.extend(preguntas)
 # --- AGREGA ESTA LÍNEA AQUÍ ---
    random.shuffle(preguntas_examen)
    # ------------------------------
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
    # 1. Obtener datos
    intento_actual = get_object_or_404(Intento, id=intento_id)

    # 2. Candado de Dueño (Privacidad) y Superusuario
    if intento_actual.estudiante != request.user and not request.user.is_superuser:
        return redirect('inicio')

    # 3. Candado de Pago (El Admin siempre pasa gratis)
    if not intento_actual.pagado_reporte and not request.user.is_superuser:
        return redirect('procesar_pago', intento_id=intento_actual.id)

    # --- LÓGICA MAESTRA (AQUÍ ESTÁ EL CAMBIO) ---

    # CASO A: ¿Ya existe el PDF guardado?
    # (Si tú le diste clic antes, o el alumno entra por 2da vez)
    if intento_actual.reporte_pdf:
        # ¡Velocidad pura! Entregamos el archivo guardado sin procesar nada.
        return FileResponse(
            intento_actual.reporte_pdf.open('rb'),
            as_attachment=True,
            filename=f"Reporte_Harper_{intento_actual.id}.pdf"
        )

    # CASO B: Es la primera vez (Generación)
    # Aquí es donde tu servidor trabaja y usa ReportLab (utils.py)

    # 4. Llamar a la función utilitaria (que devuelve el buffer)
    buffer = generar_pdf_diagnostico(intento_actual)

    # 5. GUARDADO AUTOMÁTICO EN BASE DE DATOS
    nombre_archivo = f"Reporte_Harper_{intento_actual.id}.pdf"

    # Guardamos el contenido del buffer en tu modelo 'Intento'
    # .getvalue() saca los bytes crudos de la memoria para guardarlos en disco
    intento_actual.reporte_pdf.save(nombre_archivo, ContentFile(buffer.getvalue()))
    intento_actual.save()

    # 6. Devolver el archivo recién creado
    return FileResponse(buffer, as_attachment=True, filename=nombre_archivo)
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
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from .models import Intento, RespuestaDetalle

@login_required
def mis_examenes(request):
    # 1. Buscamos todos los exámenes que ha dado el alumno logueado, del más reciente al más antiguo
    intentos = Intento.objects.filter(estudiante=request.user).order_by('-fecha_inicio')
    
    historial_procesado = []

    for intento in intentos:
        info_intento = {
            'intento': intento,
            'semaforo': {'verdes': [], 'amarillos': [], 'rojos': []},
            'total_preguntas': 0,
            'aciertos': 0
        }

        # 2. Solo calculamos el semáforo si el alumno pagó el Nivel 1 (Diagnóstico S/10) o Nivel 2 (VIP S/25)
        if intento.nivel_acceso >= 1 or intento.pagado_reporte:
            respuestas = RespuestaDetalle.objects.filter(intento=intento)
            info_intento['total_preguntas'] = respuestas.count()
            info_intento['aciertos'] = respuestas.filter(es_correcta=True).count()

            # Agrupamos los aciertos por curso (Asignatura)
            cursos_stats = {}
            for resp in respuestas:
                curso_nombre = resp.pregunta.asignatura.nombre
                if curso_nombre not in cursos_stats:
                    cursos_stats[curso_nombre] = {'total': 0, 'correctas': 0}
                
                cursos_stats[curso_nombre]['total'] += 1
                if resp.es_correcta:
                    cursos_stats[curso_nombre]['correctas'] += 1

            # 3. Clasificamos cada curso en el Semáforo según su % de éxito
            for curso, stats in cursos_stats.items():
                porcentaje = (stats['correctas'] / stats['total']) * 100 if stats['total'] > 0 else 0
                item_curso = {'nombre': curso, 'porcentaje': round(porcentaje, 1)}

                if porcentaje >= 70:
                    info_intento['semaforo']['verdes'].append(item_curso)
                elif porcentaje >= 40:
                    info_intento['semaforo']['amarillos'].append(item_curso)
                else:
                    info_intento['semaforo']['rojos'].append(item_curso)

        historial_procesado.append(info_intento)

    return render(request, 'simulacro/mis_examenes.html', {'historial': historial_procesado})
@login_required
def descargar_solucionario_pdf(request, intento_id):
    # 1. Validamos que el examen exista y pertenezca al estudiante
    intento = get_object_or_404(Intento, id=intento_id, estudiante=request.user)

    # 2. Blindaje de Seguridad: Solo Nivel 2 (VIP S/ 25) puede acceder
    if intento.nivel_acceso < 2:
        return HttpResponse("⚠️ Acceso denegado. Debes adquirir el Paquete VIP (S/ 25.00) en tu Dashboard para acceder al solucionario.", status=403)

    # 3. Traemos las respuestas y abrimos la nueva plantilla HTML con MathJax
    respuestas = RespuestaDetalle.objects.filter(intento=intento).select_related('pregunta', 'pregunta__asignatura')
    
    context = {
        'intento': intento,
        'respuestas': respuestas,
    }
    return render(request, 'simulacro/solucionario_vip.html', context)
from django.shortcuts import render
from .models import Pregunta, Area, MatrizPeso # Asegúrate de importar esto

def imprimir_examen_admin(request):
    # 1. Traemos todas las áreas de tu base de datos (Ingenierías, Sociales, Biomédicas)
    areas_disponibles = Area.objects.all()
    
    # 2. Capturamos lo que el admin pide en el panel
    etiqueta = request.GET.get('etiqueta', 'SIMULACRO_4') # Por defecto la que uses
    area_id = request.GET.get('area_id') 
    respuestas = request.GET.get('respuestas', 'final') 
    
    preguntas_examen = []
    area_seleccionada = None
    preguntas_agrupadas = {}

    # 3. Si el admin seleccionó un área, armamos el examen oficial
    if area_id:
        area_seleccionada = Area.objects.get(id=area_id)
        # Consultamos la matriz de pesos para saber cuántas preguntas van por curso
        configuraciones = MatrizPeso.objects.filter(area=area_seleccionada)
        
        for config in configuraciones:
            # Jalamos exactamente la cantidad de preguntas que dicta el sistema
            preguntas = Pregunta.objects.filter(
                asignatura=config.asignatura,
                etiqueta=etiqueta
            ).select_related('asignatura').prefetch_related('alternativas').order_by('?')[:config.cantidad_preguntas]
            
            # Las guardamos agrupadas por curso automáticamente
            curso_nombre = config.asignatura.nombre
            preguntas_agrupadas[curso_nombre] = preguntas
            
            # También guardamos una lista plana para el solucionario final
            preguntas_examen.extend(preguntas)

    contexto = {
        'areas': areas_disponibles,
        'area_seleccionada': area_seleccionada,
        'preguntas_agrupadas': preguntas_agrupadas,
        'preguntas_planas': preguntas_examen,
        'etiqueta': etiqueta,
        'respuestas_modo': respuestas,
    }
    
    return render(request, 'simulacro/imprimir_examen.html', contexto)