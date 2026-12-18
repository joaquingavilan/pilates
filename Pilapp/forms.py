from django import forms
from .models import *

class PersonaForm(forms.ModelForm):
    class Meta:
        model = Persona
        fields = ['nombre', 'apellido', 'telefono', 'ruc', 'observaciones']

class AlumnoForm(forms.ModelForm):
    class Meta:
        model = Alumno
        fields = ['canal_captacion', 'ultima_clase']

# forms.py
from django import forms
from .models import Alumno, Paquete

class RegistrarPaqueteForm(forms.Form):
    alumno = forms.ModelChoiceField(
        queryset=Alumno.objects.none(),
        required=False, 
        label="Alumno"
    )
    paquete = forms.ModelChoiceField(
        queryset=Paquete.objects.none(),
        required=False, 
        label="Paquete"
    )

    def __init__(self, *args, negocio, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['alumno'].queryset = Alumno.objects.del_negocio(negocio)
        self.fields['paquete'].queryset = Paquete.objects.del_negocio(negocio)
    # Aquí no definimos los turnos ni las fechas fijas, porque los manejaremos manualmente
    # vía el dict request.POST.
