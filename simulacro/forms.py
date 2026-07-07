from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import PerfilEstudiante

# 1. Lista Oficial de Carreras UNSA clasificadas por Área
CARRERAS_UNSA = [
    ('Biomédicas', (
        ('Medicina Humana', 'Medicina Humana'),
        ('Enfermeria', 'Enfermería'),
        ('Biologia', 'Biología'),
        ('Ciencias de la Nutricion', 'Ciencias de la Nutrición'),
        ('Agronomia', 'Agronomía'),
        ('Ingenieria Pesquera', 'Ingeniería Pesquera'),
    )),
    ('Ingenierías', (
        ('Arquitectura', 'Arquitectura'),
        ('Ingenieria Civil', 'Ingeniería Civil'),
        ('Ingenieria Ambiental', 'Ingeniería Ambiental'),
        ('Ingenieria Sanitaria', 'Ingeniería Sanitaria'),
        ('Ingenieria de Sistemas', 'Ingeniería de Sistemas'),
        ('Ciencia de la Computacion', 'Ciencia de la Computación'),
        ('Ingenieria Industrial', 'Ingeniería Industrial'),
        ('Ingenieria Mecanica', 'Ingeniería Mecánica'),
        ('Ingenieria Metalurgica', 'Ingeniería Metalúrgica'),
        ('Ingenieria Electronica', 'Ingeniería Electrónica'),
        ('Ingenieria de Telecomunicaciones', 'Ingeniería de Telecomunicaciones'),
        ('Ingenieria de Minas', 'Ingeniería de Minas'),
        ('Ingenieria Geologica', 'Ingeniería Geológica'),
        ('Ingenieria Geofisica', 'Ingeniería Geofísica'),
        ('Ingenieria de Materiales', 'Ingeniería de Materiales'),
        ('Ingenieria Quimica', 'Ingeniería Química'),
        ('Ingenieria de Industrias Alimentarias', 'Ingeniería de Industrias Alimentarias'),
        ('Matematicas', 'Matemáticas'),
        ('Fisica', 'Física'),
        ('Quimica', 'Química'),
    )),
    ('Sociales', (
        ('Derecho', 'Derecho'),
        ('Administracion', 'Administración'),
        ('Contabilidad', 'Contabilidad'),
        ('Psicologia', 'Psicología'),
        ('Educacion', 'Educación'),
        ('Turismo y Hoteleria', 'Turismo y Hotelería'),
        ('Antropologia', 'Antropología'),
        ('Trabajo Social', 'Trabajo Social'),
        ('Sociologia', 'Sociología'),
        ('Historia', 'Historia'),
        ('Artes', 'Artes'),
        ('Relaciones Industriales', 'Relaciones Industriales'),
        ('Gestion', 'Gestión'),
        ('Ciencias de la Comunicacion', 'Ciencias de la Comunicación'),
        ('Literatura y Linguistica', 'Literatura y Lingüística'),
        ('Filosofia', 'Filosofía'),
        ('Economia', 'Economía'),
        ('Finanzas', 'Finanzas'),
        ('Banca y Seguros', 'Banca y Seguros'),
        ('Marketing', 'Marketing'),
    ))
]

class RegistroUsuarioForm(UserCreationForm):
    # Campo DNI configurado estrictamente para 8 números
    username = forms.CharField(
        max_length=8, 
        min_length=8, 
        required=True, 
        label="DNI (Será tu usuario único)",
        widget=forms.TextInput(attrs={
            'pattern': '[0-9]{8}', 
            'title': 'Debe ingresar exactamente los 8 números de su DNI',
            'placeholder': 'Ej: 76543210'
        })
    )
    first_name = forms.CharField(max_length=30, required=True, label="Nombres")
    last_name = forms.CharField(max_length=30, required=True, label="Apellidos")
    telefono = forms.CharField(max_length=15, required=True, label="Número de Celular")
    
    # Campo de selección para evitar carreras mal escritas
    carrera = forms.ChoiceField(choices=CARRERAS_UNSA, required=True, label="Carrera a la que postulas")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name')

    # Validación backend: Verifica que el DNI sean puros números
    def clean_username(self):
        username = self.cleaned_data.get('username')
        if not username.isdigit():
            raise forms.ValidationError("El DNI debe contener únicamente números sin espacios ni letras.")
        return username

    # Limpieza automática: quita espacios extra en los extremos (.strip) y convierte a MAYÚSCULAS (.upper)
    def clean_first_name(self):
        return self.cleaned_data.get('first_name', '').strip().upper()

    def clean_last_name(self):
        return self.cleaned_data.get('last_name', '').strip().upper()

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        
        if commit:
            user.save()
            # Guardamos o actualizamos de forma segura el perfil del estudiante
            PerfilEstudiante.objects.update_or_create(
                user=user,
                defaults={
                    'telefono': self.cleaned_data['telefono'],
                    'carrera': self.cleaned_data['carrera']
                }
            )
        return user