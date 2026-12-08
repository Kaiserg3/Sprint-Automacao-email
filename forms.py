from django import forms
from .models import Contato, Envio


# [1] CRUD de Contato
class ContatoForm(forms.ModelForm):
    class Meta:
        model = Contato
        fields = ["nome", "email", "status"]


# [2] CRUD de Envio — o campo "contato" só lista contatos do usuário logado
class EnvioForm(forms.ModelForm):
    class Meta:
        model = Envio
        fields = ["contato", "assunto", "corpo", "status"]

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        if usuario is not None:
            self.fields["contato"].queryset = Contato.objects.filter(usuario=usuario)


# [3] Funcionalidade de negócio: upload da planilha de contatos (.csv, até 2 MB)
class ImportarContatosForm(forms.Form):
    arquivo = forms.FileField(label="Planilha de contatos (.csv)")

    def clean_arquivo(self):
        arquivo = self.cleaned_data["arquivo"]
        if not arquivo.name.lower().endswith(".csv"):
            raise forms.ValidationError("Envie um arquivo .csv (no Excel: Salvar como → CSV).")
        if arquivo.size > 2 * 1024 * 1024:
            raise forms.ValidationError("O arquivo passa de 2 MB.")
        return arquivo


# [4] Funcionalidade de negócio: criar envios em lote.
# Só contatos VÁLIDOS do próprio usuário aparecem para seleção.
class DisparoForm(forms.Form):
    contatos = forms.ModelMultipleChoiceField(
        queryset=Contato.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        label="Contatos",
        error_messages={"required": "Selecione pelo menos um contato."},
    )
    assunto = forms.CharField(label="Assunto", max_length=200)
    corpo = forms.CharField(label="Corpo do email", widget=forms.Textarea)

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        if usuario is not None:
            self.fields["contatos"].queryset = Contato.objects.filter(
                usuario=usuario, status="valido"
            ).order_by("nome")
