from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    SetPasswordForm,
    UserCreationForm,
)

User = get_user_model()


class RegisterForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "city")

    def clean_email(self) -> str:
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Пользователь с таким email уже зарегистрирован.")
        return email


class LoginForm(AuthenticationForm):
    pass


class ProfilePasswordForm(PasswordChangeForm):
    pass


class ForgotPasswordForm(forms.Form):
    email = forms.EmailField(label="Email")

    def clean_email(self) -> str:
        return self.cleaned_data["email"].strip().lower()


class ResetPasswordForm(SetPasswordForm):
    pass
