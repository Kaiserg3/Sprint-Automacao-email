from django.conf import settings
from django.db import models


# [1] Contato — a pessoa/RH que recebe os emails de prospecção
class Contato(models.Model):
    STATUS_CHOICES = [
        ("valido", "Válido"),
        ("invalido", "Inválido (bounce)"),
    ]

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="contatos"
    )
    nome = models.CharField("Nome", max_length=150)
    email = models.EmailField("Email")
    status = models.CharField("Status", max_length=10, choices=STATUS_CHOICES, default="valido")
    criado_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.nome


# [2] Envio — um email para um Contato (1 Contato -> N Envios)
class Envio(models.Model):
    STATUS_CHOICES = [
        ("enviado", "Enviado"),
        ("pendente", "Pendente"),
        ("bounce", "Bounce (falhou)"),
    ]

    contato = models.ForeignKey(Contato, on_delete=models.CASCADE, related_name="envios")
    assunto = models.CharField("Assunto", max_length=200)
    corpo = models.TextField("Corpo do email")
    status = models.CharField("Status", max_length=10, choices=STATUS_CHOICES, default="pendente")
    data_envio = models.DateTimeField("Data de envio", auto_now_add=True)

    def __str__(self):
        return f"{self.assunto} → {self.contato.nome}"

    # [3] Regra de negócio: envio com bounce marca o contato como inválido.
    # Fica no save() para valer em qualquer tela que salve um Envio (CRUD, admin etc.).
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.status == "bounce" and self.contato.status != "invalido":
            self.contato.status = "invalido"
            self.contato.save(update_fields=["status"])
