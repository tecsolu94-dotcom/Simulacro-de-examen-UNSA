from django.urls import path
from django.contrib.auth import views as auth_views # Importamos las vistas de Django
from . import views
from django.urls import path, include

urlpatterns = [
    # Inicio y General
    path('admin-print/', views.imprimir_examen_admin, name='imprimir_examen'),
    path('', views.inicio, name='inicio'),
    path('ranking/', views.ver_ranking, name='ranking'),

    # Autenticación (Centralizada)
    path('registro/', views.registro, name='registro'),
    path('accounts/login/', auth_views.LoginView.as_view(template_name='simulacro/login.html'), name='login'),
    path('accounts/', include('django.contrib.auth.urls')),

    # Flujo de Examen
    path('examen/<int:area_id>/', views.realizar_examen, name='realizar_examen'),
    path('resultado/<int:intento_id>/', views.ver_resultado, name='ver_resultado'),

    # Pagos y Servicios Externos
    path('pagar/<int:intento_id>/', views.procesar_pago, name='procesar_pago'),
    path('reporte/<int:intento_id>/', views.generar_reporte_pdf, name='generar_reporte_pdf'),

    # Recursos Dinámicos (QR)
    path('qr_whatsapp/<int:intento_id>/', views.generar_qr_whatsapp, name='generar_qr_whatsapp'),
    path('qr_resultado/<int:intento_id>/', views.generar_qr_resultado, name='generar_qr_resultado'),
    path('reporte_pdf/<int:intento_id>/', views.generar_reporte_pdf, name='descargar_pdf'),
    
    path('mis-examenes/', views.mis_examenes, name='mis_examenes'),
   

    
    # Agrégalo a tu lista de urlpatterns:
    path('descargar-solucionario/<int:intento_id>/', views.descargar_solucionario_pdf, name='descargar_solucionario_pdf'),
]