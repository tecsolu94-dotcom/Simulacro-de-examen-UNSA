from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import PerfilEstudiante

class RegistroUsuarioForm(UserCreationForm):
    # Agregamos campos visuales que Django ya tiene pero oculta por defecto
    first_name = forms.CharField(max_length=30, required=True, label="Nombres")
    last_name = forms.CharField(max_length=30, required=True, label="Apellidos")
    
    # Agregamos los campos extra de nuestro Perfil
    telefono = forms.CharField(max_length=15, required=True, label="Número de Celular")
    carrera = forms.CharField(max_length=100, required=True, label="Carrera a la que postulas")

    class Meta(UserCreationForm.Meta):
        model = User
        # Orden en que aparecerán en la pantalla
        fields = UserCreationForm.Meta.fields + ('first_name', 'last_name')

    def save(self, commit=True):
        # 1. Guardamos el Usuario (User) primero
        user = super().save(commit=False)
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        
        if commit:
            user.save()
            # 2. Guardamos el Perfil (Teléfono y Carrera)
            PerfilEstudiante.objects.create(
                user=user,
                telefono=self.cleaned_data['telefono'],
                carrera=self.cleaned_data['carrera']
            )
        return user