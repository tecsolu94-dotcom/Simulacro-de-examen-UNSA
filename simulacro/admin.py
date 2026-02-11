from django.contrib import admin
from django.utils.html import strip_tags
from .models import Area, Asignatura, MatrizPeso, Pregunta, Alternativa, Intento, RespuestaDetalle

# 1. Configuración para Áreas (Simple)
admin.site.register(Area)

# 2. Configuración para Asignaturas
@admin.register(Asignatura)
class AsignaturaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'eje_tematico')
    list_filter = ('eje_tematico',)
    search_fields = ('nombre',)

# 3. Configuración para la Matriz de Pesos
@admin.register(MatrizPeso)
class MatrizPesoAdmin(admin.ModelAdmin):
    list_display = ('area', 'asignatura', 'peso_pregunta', 'cantidad_preguntas')
    list_filter = ('area', 'asignatura__eje_tematico')
    list_editable = ('peso_pregunta', 'cantidad_preguntas')

# --- NUEVO: Configuración para manejar las alternativas dentro de la pregunta ---
class AlternativaInline(admin.TabularInline):
    model = Alternativa
    extra = 5  # Muestra 5 espacios (A, B, C, D, E)
    fields = ('texto', 'imagen', 'es_correcta')

# 4. Configuración para el Banco de Preguntas (ACTUALIZADO)
@admin.register(Pregunta)
class PreguntaAdmin(admin.ModelAdmin):
    inlines = [AlternativaInline] # <--- AGREGADO: Aquí conectamos las alternativas
    list_display = ('texto_corto', 'asignatura', 'tema_especifico', 'tiene_imagen')
    list_filter = ('asignatura__eje_tematico', 'asignatura')
    search_fields = ('texto_pregunta', 'tema_especifico')

    def texto_corto(self, obj):
        # Como ahora usamos CKEditor, limpiamos las etiquetas HTML para el listado
        return strip_tags(obj.texto_pregunta)[:50] + "..."
    texto_corto.short_description = "Enunciado"

    def tiene_imagen(self, obj):
        return "✅ Sí" if obj.imagen else "❌ No"
    tiene_imagen.short_description = "Imagen Principal"

# 5. Ver los exámenes de los alumnos
class RespuestaInline(admin.TabularInline):
    model = RespuestaDetalle
    # Cambiamos 'respuesta_usuario' por 'opcion_marcada'
    readonly_fields = ('pregunta', 'opcion_marcada', 'es_correcta')
    extra = 0
    can_delete = False


@admin.action(description='Habilitar descarga de PDF (Pago Confirmado)')
def activar_descarga(modeladmin, request, queryset):
    # Esto actualiza TODOS los seleccionados de una sola vez
    updated_count = queryset.update(pagado_reporte=True)

    # Un mensajito para confirmar que funcionó
    modeladmin.message_user(request, f"{updated_count} exámenes han sido habilitados para descarga.")

@admin.register(Intento)
class IntentoAdmin(admin.ModelAdmin):
    list_display = ('estudiante', 'area', 'fecha_inicio', 'puntaje_final', 'pagado_reporte')
    list_filter = ('area', 'pagado_reporte', 'fecha_inicio')
    inlines = [RespuestaInline] # Mantienes tus inlines originales

    # 2. Agrega la lista de acciones aquí
    actions = [activar_descarga]