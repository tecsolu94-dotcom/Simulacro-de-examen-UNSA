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
import os
import re
from django.shortcuts import get_object_or_404
from django.http import HttpResponse
from django.contrib.auth.decorators import login_required
from django.utils.html import strip_tags
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable, Image, KeepTogether
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

@login_required
def descargar_solucionario_pdf(request, intento_id):
    # 1. Validamos que el examen exista y pertenezca al estudiante
    intento = get_object_or_404(Intento, id=intento_id, estudiante=request.user)

    # 2. Blindaje de Seguridad: Solo Nivel 2 (VIP S/ 25) puede descargarlo
    if intento.nivel_acceso < 2:
        return HttpResponse("⚠️ Acceso denegado. Debes adquirir el Paquete VIP (S/ 25.00) en tu Dashboard para descargar el solucionario.", status=403)

    # --- FUNCIÓN INTELIGENTE PARA DECODIFICAR LATEX A TEXTO LIMPIO ---
    def limpiar_ecuaciones(texto):
        if not texto:
            return ""
        # Convertimos los saltos de línea de teclado o etiquetas HTML en saltos de ReportLab
        texto = texto.replace('<p>', '').replace('</p>', '<br/><br/>')
        texto = texto.replace('<br>', '<br/>').replace('\n', '<br/>')
        # Limpiamos códigos comunes de LaTeX para que se lean de forma tipográfica limpia
        texto = re.sub(r'\\text\{([^}]*)\}', r'\1', texto) # Transforma \text{Ca} en Ca
        texto = re.sub(r'\\approx', '≈', texto)            # Transforma \approx en ≈
        texto = re.sub(r'\\leq', '≤', texto)               # Transforma \leq en ≤
        texto = re.sub(r'\\geq', '≥', texto)               # Transforma \geq en ≥
        texto = re.sub(r'\\cdot', '·', texto)              # Transforma \cdot en ·
        texto = texto.replace('$', '')                     # Elimina los símbolos de dólar
        return texto

    # 3. Configuración del archivo HTTP para que el navegador lo descargue
    response = HttpResponse(content_type='application/pdf')
    nombre_archivo = f"Solucionario_UNSA_{intento.area.nombre}_{request.user.username}.pdf"
    response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'

    doc = SimpleDocTemplate(response, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    elementos = []
    styles = getSampleStyleSheet()

    # --- ESTILOS VISUALES INSTITUCIONALES VILLTECC ---
    estilo_titulo = ParagraphStyle('Titulo', parent=styles['Heading1'], fontSize=16, textColor=colors.HexColor('#8b0000'), alignment=1, spaceAfter=6)
    estilo_licencia = ParagraphStyle('Licencia', parent=styles['Normal'], fontSize=8.5, textColor=colors.HexColor('#555555'), alignment=1, spaceAfter=15)
    
    # Estilo del enunciado (Ahora con leading/interlineado ajustado para que no se superpongan las letras)
    estilo_pregunta = ParagraphStyle('Pregunta', parent=styles['Heading3'], fontSize=11, leading=15, textColor=colors.HexColor('#1e293b'), spaceBefore=10, spaceAfter=6)
    
    # Estilo de la caja verde de resolución (Con interlineado amplio y márgenes elegantes)
    estilo_sol_texto = ParagraphStyle('SolTexto', parent=styles['Normal'], fontSize=9.5, leading=14, textColor=colors.HexColor('#166534'), backColor=colors.HexColor('#f0fdf4'), borderPadding=10, spaceBefore=6, spaceAfter=12)

    # --- ENCABEZADO ANTIPIRATERÍA ---
    elementos.append(Paragraph("🏆 SOLUCIONARIO OFICIAL VILLTECC - SIMULACRO UNSA", estilo_titulo))
    texto_licencia = f"<b>DOCUMENTO LICENCIADO EXCLUSIVAMENTE PARA:</b> {request.user.first_name} {request.user.last_name} (DNI: {request.user.username})<br/><i>Queda estrictamente prohibida su difusión en grupos de WhatsApp o redes sociales. El sistema rastrea descargas ilegales.</i>"
    elementos.append(Paragraph(texto_licencia, estilo_licencia))
    elementos.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#8b0000'), spaceAfter=15))

    # --- CUERPO: RECORREMOS TODAS LAS PREGUNTAS DEL EXAMEN ---
    respuestas = RespuestaDetalle.objects.filter(intento=intento).select_related('pregunta', 'pregunta__asignatura')

    for i, resp in enumerate(respuestas, start=1):
        # Creamos una lista temporal para guardar todo lo de ESTA pregunta
        bloque_pregunta = []
        
        pregunta = resp.pregunta
        
        # 1. Enunciado procesado por nuestro limpiador tipográfico en lugar de strip_tags
        enunciado_limpio = limpiar_ecuaciones(pregunta.texto_pregunta)
        txt_pregunta = f"<b>Pregunta {i} [{pregunta.asignatura.nombre}]:</b> {enunciado_limpio}"
        bloque_pregunta.append(Paragraph(txt_pregunta, estilo_pregunta))

        # 2. Indicador visual de acierto o fallo
        icono = "■ ¡Respuesta Correcta!" if resp.es_correcta else "■ Fallaste o no respondiste"
        color_icono = "#16a34a" if resp.es_correcta else "#dc2626"
        bloque_pregunta.append(Paragraph(f"<font color='{color_icono}'><b>{icono}</b></font>", styles['Normal']))
        bloque_pregunta.append(Spacer(1, 6))

        # 3. Texto de la solución sin repetir títulos innecesariamente
        if pregunta.solucion_texto:
            sol_limpia = limpiar_ecuaciones(pregunta.solucion_texto)
            txt_solucion = f"<b>💡 EXPLICACIÓN PASO A PASO:</b><br/><br/>{sol_limpia}"
        else:
            txt_solucion = "<b>💡 EXPLICACIÓN:</b><br/>Solución detallada en proceso de actualización por el docente."
            
        bloque_pregunta.append(Paragraph(txt_solucion, estilo_sol_texto))

        # 4. Si subiste una foto resuelta a mano (solucion_imagen), la incrustamos
        if pregunta.solucion_imagen and hasattr(pregunta.solucion_imagen, 'path'):
            ruta_imagen = pregunta.solucion_imagen.path
            if os.path.exists(ruta_imagen):
                try:
                    img = Image(ruta_imagen)
                    img._restrictSize(400, 250)
                    img.hAlign = 'CENTER'
                    bloque_pregunta.append(Spacer(1, 4))
                    bloque_pregunta.append(img)
                    bloque_pregunta.append(Spacer(1, 6))
                except Exception:
                    pass

        bloque_pregunta.append(Spacer(1, 8))
        bloque_pregunta.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cbd5e1'), spaceAfter=14))

        # 5. EL TRUCO DE ORO: Envolvemos todo el bloque en un KeepTogether para que nunca se parta en dos páginas
        elementos.append(KeepTogether(bloque_pregunta))

    # Construimos el PDF y lo enviamos al navegador
    doc.build(elementos)
    return response