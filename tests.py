from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import Contato, Envio
from .services import importar_contatos_csv, PlanilhaInvalida


def csv_file(conteudo, nome="contatos.csv"):
    return SimpleUploadedFile(nome, conteudo.encode("utf-8"), content_type="text/csv")


class BaseTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("kaiser", "k@teste.com", "senha12345")
        self.outro = User.objects.create_user("outro", "o@teste.com", "senha12345")
        self.client.login(username="kaiser", password="senha12345")


# [1] Regra de negócio: bounce marca o contato como inválido
class RegraBounceTests(BaseTest):
    def test_bounce_marca_contato_invalido(self):
        c = Contato.objects.create(usuario=self.user, nome="Alfa", email="rh@alfa.com")
        Envio.objects.create(contato=c, assunto="Oi", corpo="Texto", status="bounce")
        c.refresh_from_db()
        self.assertEqual(c.status, "invalido")

    def test_envio_enviado_nao_altera_contato(self):
        c = Contato.objects.create(usuario=self.user, nome="Alfa", email="rh@alfa.com")
        Envio.objects.create(contato=c, assunto="Oi", corpo="Texto", status="enviado")
        c.refresh_from_db()
        self.assertEqual(c.status, "valido")

    def test_editar_envio_para_bounce_pela_tela(self):
        c = Contato.objects.create(usuario=self.user, nome="Alfa", email="rh@alfa.com")
        e = Envio.objects.create(contato=c, assunto="Oi", corpo="Texto", status="pendente")
        self.client.post(reverse("envio_update", args=[e.pk]),
                         {"contato": c.pk, "assunto": "Oi", "corpo": "Texto", "status": "bounce"})
        c.refresh_from_db()
        self.assertEqual(c.status, "invalido")


# [2] Importação de contatos por CSV
class ImportacaoTests(BaseTest):
    def test_importa_validos_ignora_duplicados_e_invalidos(self):
        Contato.objects.create(usuario=self.user, nome="Já existe", email="existe@x.com")
        arquivo = csv_file("nome,email\nAna,ana@x.com\nBia,bia@x.com\nJá existe,EXISTE@x.com\nCarlos,sem-arroba\n,vazio@x.com\nAna de novo,ana@x.com\n")
        r = importar_contatos_csv(arquivo, self.user)
        self.assertEqual(r["importados"], 2)
        self.assertEqual(r["duplicados"], 2)  # existente + repetido no arquivo
        self.assertEqual(len(r["invalidos"]), 2)
        self.assertEqual(Contato.objects.filter(usuario=self.user).count(), 3)

    def test_aceita_ponto_e_virgula_do_excel_brasileiro(self):
        r = importar_contatos_csv(csv_file("Nome;Email\nAna;ana@x.com\n"), self.user)
        self.assertEqual(r["importados"], 1)

    def test_rejeita_arquivo_sem_colunas_certas(self):
        with self.assertRaises(PlanilhaInvalida):
            importar_contatos_csv(csv_file("a,b\n1,2\n"), self.user)

    def test_mesmo_email_pode_existir_para_usuarios_diferentes(self):
        Contato.objects.create(usuario=self.outro, nome="Ana", email="ana@x.com")
        r = importar_contatos_csv(csv_file("nome,email\nAna,ana@x.com\n"), self.user)
        self.assertEqual(r["importados"], 1)

    def test_tela_importa_e_mostra_resultado(self):
        r = self.client.post(reverse("importar_contatos"), {"arquivo": csv_file("nome,email\nAna,ana@x.com\n")})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["resultado"]["importados"], 1)

    def test_tela_rejeita_arquivo_que_nao_e_csv(self):
        r = self.client.post(reverse("importar_contatos"), {"arquivo": csv_file("x", nome="contatos.txt")})
        self.assertFalse(r.context["form"].is_valid())
        self.assertEqual(Contato.objects.count(), 0)


# [3] Criação de envios em lote
class DisparoTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.a = Contato.objects.create(usuario=self.user, nome="Ana", email="ana@x.com")
        self.b = Contato.objects.create(usuario=self.user, nome="Bia", email="bia@x.com")
        self.inv = Contato.objects.create(usuario=self.user, nome="Inválido", email="inv@x.com", status="invalido")
        self.alheio = Contato.objects.create(usuario=self.outro, nome="Alheio", email="al@x.com")

    def test_cria_um_envio_pendente_por_contato(self):
        r = self.client.post(reverse("disparar_envios"),
                             {"contatos": [self.a.pk, self.b.pk], "assunto": "Olá", "corpo": "Texto"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Envio.objects.count(), 2)
        self.assertTrue(all(e.status == "pendente" for e in Envio.objects.all()))

    def test_contato_invalido_nao_pode_ser_selecionado(self):
        self.client.post(reverse("disparar_envios"),
                         {"contatos": [self.inv.pk], "assunto": "Olá", "corpo": "Texto"})
        self.assertEqual(Envio.objects.count(), 0)

    def test_contato_de_outro_usuario_nao_pode_ser_selecionado(self):
        self.client.post(reverse("disparar_envios"),
                         {"contatos": [self.alheio.pk], "assunto": "Olá", "corpo": "Texto"})
        self.assertEqual(Envio.objects.count(), 0)

    def test_exige_ao_menos_um_contato(self):
        r = self.client.post(reverse("disparar_envios"), {"assunto": "Olá", "corpo": "Texto"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Envio.objects.count(), 0)


# [4] Painel de resumo
class PainelTests(BaseTest):
    def test_numeros_do_resumo(self):
        a = Contato.objects.create(usuario=self.user, nome="Ana", email="ana@x.com")
        b = Contato.objects.create(usuario=self.user, nome="Bia", email="bia@x.com")
        Contato.objects.create(usuario=self.outro, nome="Alheio", email="al@x.com")
        Envio.objects.create(contato=a, assunto="1", corpo="x", status="enviado")
        Envio.objects.create(contato=a, assunto="2", corpo="x", status="enviado")
        Envio.objects.create(contato=b, assunto="3", corpo="x", status="enviado")
        Envio.objects.create(contato=b, assunto="4", corpo="x", status="bounce")
        Envio.objects.create(contato=a, assunto="5", corpo="x", status="pendente")
        ctx = self.client.get(reverse("painel")).context
        self.assertEqual(ctx["total_contatos"], 2)       # não conta o contato do outro usuário
        self.assertEqual(ctx["contatos_invalidos"], 1)   # b virou inválido pelo bounce
        self.assertEqual(ctx["total_envios"], 5)
        self.assertEqual(ctx["enviados"], 3)
        self.assertEqual(ctx["pendentes"], 1)
        self.assertEqual(ctx["bounces"], 1)
        self.assertEqual(ctx["taxa_bounce"], 25.0)       # 1 bounce / (3 enviados + 1 bounce)


# [5] Todas as telas novas exigem login
class LoginObrigatorioTests(TestCase):
    def test_telas_redirecionam_para_login(self):
        for nome in ("painel", "importar_contatos", "disparar_envios"):
            r = self.client.get(reverse(nome))
            self.assertEqual(r.status_code, 302, nome)
            self.assertIn("/login/", r["Location"], nome)
