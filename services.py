import csv
import io

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from .models import Contato

# [1] Limite de linhas por arquivo, para não travar o servidor com planilhas gigantes
LIMITE_LINHAS = 5000


# [2] Erro de estrutura do arquivo (ex.: faltam as colunas nome e email)
class PlanilhaInvalida(Exception):
    pass


# [3] Lê o arquivo como texto. Excel em português costuma salvar CSV em latin-1
def _ler_texto(arquivo):
    bruto = arquivo.read()
    for codificacao in ("utf-8-sig", "latin-1"):
        try:
            return bruto.decode(codificacao)
        except UnicodeDecodeError:
            continue
    raise PlanilhaInvalida("Não foi possível ler o arquivo.")


# [4] Importação em lote: valida cada linha e cria os Contatos de uma vez (bulk_create)
def importar_contatos_csv(arquivo, usuario):
    texto = _ler_texto(arquivo)
    linhas = texto.splitlines()
    if not linhas:
        raise PlanilhaInvalida("O arquivo está vazio.")
    if len(linhas) - 1 > LIMITE_LINHAS:
        raise PlanilhaInvalida(f"O arquivo tem mais de {LIMITE_LINHAS} linhas.")

    # Excel brasileiro usa ";" como separador; o padrão internacional é ","
    delimitador = ";" if linhas[0].count(";") > linhas[0].count(",") else ","
    leitor = csv.DictReader(io.StringIO(texto), delimiter=delimitador)
    colunas = {(c or "").strip().lower(): c for c in (leitor.fieldnames or [])}
    if "nome" not in colunas or "email" not in colunas:
        raise PlanilhaInvalida("A primeira linha precisa ter as colunas 'nome' e 'email'.")

    # Emails que o usuário já tem, para não duplicar (comparação sem diferenciar maiúsculas)
    existentes = {e.lower() for e in Contato.objects.filter(usuario=usuario).values_list("email", flat=True)}
    novos, duplicados, invalidos = [], 0, []

    for numero, linha in enumerate(leitor, start=2):  # linha 1 é o cabeçalho
        nome = (linha.get(colunas["nome"]) or "").strip()
        email = (linha.get(colunas["email"]) or "").strip().lower()
        if not nome and not email:
            continue
        if not nome:
            invalidos.append((numero, "nome vazio"))
            continue
        try:
            validate_email(email)
        except ValidationError:
            invalidos.append((numero, f"email inválido ({email or 'vazio'})"))
            continue
        if email in existentes:
            duplicados += 1
            continue
        existentes.add(email)
        novos.append(Contato(usuario=usuario, nome=nome[:150], email=email))

    Contato.objects.bulk_create(novos)
    return {"importados": len(novos), "duplicados": duplicados, "invalidos": invalidos}
