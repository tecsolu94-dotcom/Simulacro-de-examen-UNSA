from django.db import models
from django.contrib.auth.models import User
from django_ckeditor_5.fields import CKEditor5Field

# 1. AREAS: Definimos los 3 canales de la UNSA
class Area(models.Model):
    NOMBRE_CHOICES = [
        ('ING', 'Ingenierías'),
        ('BIO', 'Biomédicas'),
        ('SOC', 'Sociales'),
        ('EXT', 'Extraordinario'),
    ]
    nombre = models.CharField(max_length=3, choices=NOMBRE_CHOICES, unique=True)

    def __str__(self):
        return self.get_nombre_display()

# 2. ASIGNATURAS: Los cursos base (Álgebra, Historia, etc.)
class Asignatura(models.Model):
    nombre = models.CharField(max_length=100) # Ej: Álgebra
    eje_tematico = models.CharField(max_length=100) # Ej: Matemática (según PDF página 1)

    def __str__(self):
        return f"{self.eje_tematico} - {self.nombre}"

# 3. MATRIZ DE PESOS: El corazón del sistema (según RCU N° 0220-2024)
# Aquí definimos cuánto vale Álgebra para Ingenierías vs Sociales
class MatrizPeso(models.Model):
    area = models.ForeignKey(Area, on_delete=models.CASCADE)
    asignatura = models.ForeignKey(Asignatura, on_delete=models.CASCADE)

    # IMPORTANTE: 7 decimales de precisión como pide la resolución
    peso_pregunta = models.DecimalField(max_digits=15, decimal_places=10)

    # Cuántas preguntas de este curso vienen en el examen
    cantidad_preguntas = models.IntegerField(default=0)

    class Meta:
        unique_together = ('area', 'asignatura') # Evita duplicados

    def __str__(self):
        return f"{self.area} - {self.asignatura}: {self.peso_pregunta} pts"

class Pregunta(models.Model):
    asignatura = models.ForeignKey('Asignatura', on_delete=models.CASCADE)
    tema_especifico = models.CharField(max_length=200, help_text="Ej: Ecuaciones Diferenciales")
    etiqueta = models.CharField(max_length=50, default='SIMULACRO_1')
    # El editor profesional para el enunciado (Texto + Fórmulas)
    texto_pregunta = CKEditor5Field('Texto de la Pregunta', config_name='default')

    # Imagen opcional para la pregunta (ej: un gráfico grande)
    imagen = models.ImageField(upload_to='preguntas/', null=True, blank=True)
    solucion_texto = CKEditor5Field(
        'Explicación / Solucionario', 
        config_name='default', 
        blank=True, 
        null=True
    )
    solucion_imagen = models.ImageField(
        upload_to='soluciones/', 
        null=True, 
        blank=True, 
        verbose_name="Foto de resolución a mano (Opcional)"
    )
    def __str__(self):
        return f"{self.asignatura} - {self.tema_especifico}"

# --- AQUÍ ESTÁ LO NUEVO: TABLA DE ALTERNATIVAS ---
class Alternativa(models.Model):
    # Relación 1 a Muchos: Una pregunta tiene muchas alternativas
    pregunta = models.ForeignKey(Pregunta, related_name='alternativas', on_delete=models.CASCADE)

    # Opciones flexibles: Puede tener texto, imagen, o ambos
    texto = models.CharField(max_length=500, blank=True, null=True, help_text="Puede incluir código LaTeX entre $")
    imagen = models.ImageField(upload_to='alternativas/', null=True, blank=True)

    # Marcamos cuál es la verdadera
    es_correcta = models.BooleanField(default=False, verbose_name="¿Es la correcta?")

    def __str__(self):
        # Si tiene texto, muestra los primeros 20 caracteres
        if self.texto:
            return f"Alternativa: {self.texto[:20]}..."
        # Si no tiene texto, asumimos que es imagen
        return f"Alternativa {self.id} (Imagen)"
# 4. BANCO DE PREGUNTAS(solo para marcas la respuesta correcta sin la foto )
#class Pregunta(models.Model):
 #   asignatura = models.ForeignKey(Asignatura, on_delete=models.CASCADE)
  #  tema_especifico = models.CharField(max_length=200, help_text="Ej: Inferencias Inmediatas")
   # texto_pregunta = CKEditor5Field('Texto de la Pregunta', config_name='default')
    #imagen = models.ImageField(upload_to='preguntas/', blank=True, null=True)

    # Opciones (Simple para empezar)
    #opcion_a = models.CharField(max_length=500)
    #opcion_b = models.CharField(max_length=500)
    #opcion_c = models.CharField(max_length=500)
    #opcion_d = models.CharField(max_length=500)
    #opcion_e = models.CharField(max_length=500)

    #respuesta_correcta = models.CharField(
     #   max_length=1,
      #  choices=[('A', 'A'), ('B', 'B'), ('C', 'C'), ('D', 'D'), ('E', 'E')]
    #)

   # def __str__(self):
       # return f"{self.asignatura} - {self.tema_especifico}"

# 5. EL EXAMEN DEL ALUMNO (INTENTO)
class Intento(models.Model):
    estudiante = models.ForeignKey(User, on_delete=models.CASCADE)
    area = models.ForeignKey(Area, on_delete=models.CASCADE)
    fecha_inicio = models.DateTimeField(auto_now_add=True)
    fecha_fin = models.DateTimeField(null=True, blank=True)
    reporte_pdf = models.FileField(upload_to='reportes_pdf/', null=True, blank=True)
    # Puntaje final calculado con alta precisión
    puntaje_final = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)

    # Esto controla si le muestras el PDF detallado o no
    pagado_reporte = models.BooleanField(default=False)
    NIVELES_ACCESO = [
        (0, 'Nivel 0: Gratis (Solo Nota Final)'),
        (1, 'Nivel 1: Diagnóstico S/ 10 (Semáforo + Reporte PDF)'),
        (2, 'Nivel 2: VIP S/ 25 (Todo + Solucionario PDF)'),
    ]
    nivel_acceso = models.IntegerField(
        choices=NIVELES_ACCESO, 
        default=0, 
        verbose_name="Nivel de Desbloqueo"
    )
    def __str__(self):
        return f"{self.estudiante.username} - {self.area} - {self.fecha_inicio.date()}"

# 6. DETALLE DE RESPUESTAS (Para generar el reporte de fallos)
class RespuestaDetalle(models.Model):
    intento = models.ForeignKey(Intento, related_name='respuestas', on_delete=models.CASCADE)
    pregunta = models.ForeignKey(Pregunta, on_delete=models.CASCADE)
    opcion_marcada = models.CharField(max_length=200, blank=True, null=True) # Puede dejarla en blanco
    es_correcta = models.BooleanField(default=False)
    # NUEVO MODELO: PERFIL DEL ESTUDIANTE
class PerfilEstudiante(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='perfil')
    telefono = models.CharField(max_length=15, blank=True, null=True)
    carrera = models.CharField(max_length=100, help_text="Ej: Ingeniería de Sistemas")

    def __str__(self):
        return f"Perfil de {self.user.username}"