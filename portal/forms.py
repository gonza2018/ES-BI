from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, SetPasswordForm


class LoginCorreoForm(AuthenticationForm):
    """Login con correo. El campo se sigue llamando `username` porque así
    lo espera Django (y django-axes), pero se presenta como correo."""

    username = forms.EmailField(
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email", "class": "form-control"}),
    )
    password = forms.CharField(
        label="Contraseña",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "class": "form-control"}),
    )

    error_messages = {
        "invalid_login": "El correo o la contraseña no son correctos.",
        "inactive": "Esta cuenta está desactivada.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class SubirPaqueteForm(forms.Form):
    archivo = forms.FileField(
        label="Paquete (.zip)",
        help_text="El zip con index.html y meta.json. Si el slug ya existe, se sube como versión nueva.",
        widget=forms.ClearableFileInput(attrs={"accept": ".zip,application/zip"}),
    )
    notificar = forms.BooleanField(
        label="Notificar a los usuarios asignados",
        required=False,
        initial=False,
        help_text="Solo para versiones nuevas de un tablero que ya existe. Arma los avisos: WhatsApp "
        "(lo enviás vos con un clic) para quien tiene celular y correo automático para quien no.",
    )


class ContrasenaAccesoForm(forms.Form):
    password = forms.CharField(
        label="Contraseña", strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "class": "form-control", "autofocus": True}),
    )


class CartaAccesoForm(forms.Form):
    paquete = forms.ModelChoiceField(label="Tablero", queryset=None, empty_label=None)
    restablecer = forms.BooleanField(
        label="Restablecer la contraseña (la persona la olvidó)",
        required=False,
        help_text="Borra la contraseña actual: la persona va a tener que crear una nueva con el enlace de esta carta.",
    )

    def __init__(self, *args, paquetes=None, tiene_contrasena=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["paquete"].queryset = paquetes
        if not tiene_contrasena:
            del self.fields["restablecer"]


def correo_provisorio(usuario):
    """True si el correo cargado es provisorio (del dominio CORREO_PROVISORIO_DOMINIO)."""
    dominio = getattr(settings, "CORREO_PROVISORIO_DOMINIO", "")
    return bool(dominio) and (usuario.email or "").lower().endswith("@" + dominio)


class CrearContrasenaForm(SetPasswordForm):
    """Creación de contraseña con el enlace de la carta. Si el correo cargado es provisorio,
    ofrece (opcional) que la persona escriba el suyo; si lo deja vacío, se conserva el provisorio."""

    correo = forms.EmailField(
        label="Su correo electrónico (opcional)",
        required=False,
        help_text="No es necesario: con el enlace o el código QR de su carta solo se le pide la contraseña. "
        "Si lo escribe, también podrá ingresar con su correo y su contraseña.",
        widget=forms.EmailInput(attrs={"autocomplete": "email", "class": "form-control", "placeholder": "nombre@ejemplo.gob.ar"}),
    )

    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs.setdefault("class", "form-control")
        if not correo_provisorio(user):
            del self.fields["correo"]

    def clean_correo(self):
        correo = (self.cleaned_data.get("correo") or "").strip().lower()
        if correo and get_user_model().objects.filter(email__iexact=correo).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("Ese correo ya está registrado. Escriba otro o deje el campo vacío.")
        return correo

    def save(self, commit=True):
        usuario = super().save(commit=False)
        if self.cleaned_data.get("correo"):
            usuario.email = self.cleaned_data["correo"]
        if commit:
            usuario.save()
        return usuario
