from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages

from .models import Contato, Envio
from .forms import ContatoForm, EnvioForm, ImportarContatosForm, DisparoForm
from .services import importar_contatos_csv, PlanilhaInvalida


# ===========================================================================
# CRUD de Contato
# ===========================================================================

# [1] Read — lista só os contatos do usuário logado
@login_required
def contato_list(request):
    contatos = Contato.objects.filter(usuario=request.user).order_by("nome")
    return render(request, "contacts/contato_list.html", {"contatos": contatos})


# [2] Create
@login_required
def contato_create(request):
    if request.method == "POST":
        form = ContatoForm(request.POST)
        if form.is_valid():
            contato = form.save(commit=False)
            contato.usuario = request.user
            contato.save()
            messages.success(request, "Contato criado com sucesso!")
            return redirect("contato_list")
    else:
        form = ContatoForm()
    return render(request, "contacts/contato_form.html", {"form": form, "titulo": "Novo contato"})


# [3] Update — get_object_or_404 com usuario=request.user bloqueia contato de outra pessoa
@login_required
def contato_update(request, pk):
    contato = get_object_or_404(Contato, pk=pk, usuario=request.user)
    if request.method == "POST":
        form = ContatoForm(request.POST, instance=contato)
        if form.is_valid():
            form.save()
            messages.success(request, "Contato atualizado com sucesso!")
            return redirect("contato_list")
    else:
        form = ContatoForm(instance=contato)
    return render(request, "contacts/contato_form.html", {"form": form, "titulo": "Editar contato"})


# [4] Delete — os Envios do contato somem junto (CASCADE)
@login_required
def contato_delete(request, pk):
    contato = get_object_or_404(Contato, pk=pk, usuario=request.user)
    if request.method == "POST":
        contato.delete()
        messages.success(request, "Contato excluído.")
        return redirect("contato_list")
    return render(request, "contacts/contato_confirm_delete.html", {"contato": contato})


# ===========================================================================
# CRUD de Envio
# ===========================================================================

# [5] Read
@login_required
def envio_list(request):
    envios = (
        Envio.objects.filter(contato__usuario=request.user)
        .select_related("contato")
        .order_by("-data_envio")
    )
    return render(request, "contacts/envio_list.html", {"envios": envios})


# [6] Create
@login_required
def envio_create(request):
    if request.method == "POST":
        form = EnvioForm(request.POST, usuario=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Envio registrado com sucesso!")
            return redirect("envio_list")
    else:
        form = EnvioForm(usuario=request.user)
    return render(request, "contacts/envio_form.html", {"form": form, "titulo": "Novo envio"})


# [7] Update — se o status virar "bounce", o contato vira inválido (regra no model)
@login_required
def envio_update(request, pk):
    envio = get_object_or_404(Envio, pk=pk, contato__usuario=request.user)
    if request.method == "POST":
        form = EnvioForm(request.POST, instance=envio, usuario=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Envio atualizado com sucesso!")
            return redirect("envio_list")
    else:
        form = EnvioForm(instance=envio, usuario=request.user)
    return render(request, "contacts/envio_form.html", {"form": form, "titulo": "Editar envio"})


# [8] Delete
@login_required
def envio_delete(request, pk):
    envio = get_object_or_404(Envio, pk=pk, contato__usuario=request.user)
    if request.method == "POST":
        envio.delete()
        messages.success(request, "Envio excluído.")
        return redirect("envio_list")
    return render(request, "contacts/envio_confirm_delete.html", {"envio": envio})


# ===========================================================================
# Funcionalidades de negócio (usam os CRUDs acima)
# ===========================================================================

# [9] Negócio 1 — Painel de resumo: números calculados a partir de Contato e Envio
@login_required
def painel(request):
    contatos = Contato.objects.filter(usuario=request.user)
    envios = Envio.objects.filter(contato__usuario=request.user)

    enviados = envios.filter(status="enviado").count()
    bounces = envios.filter(status="bounce").count()
    base = enviados + bounces  # só conta envios que já tiveram resultado
    taxa_bounce = round(bounces * 100 / base, 1) if base else 0

    contexto = {
        "total_contatos": contatos.count(),
        "contatos_invalidos": contatos.filter(status="invalido").count(),
        "total_envios": envios.count(),
        "enviados": enviados,
        "pendentes": envios.filter(status="pendente").count(),
        "bounces": bounces,
        "taxa_bounce": taxa_bounce,
        "ultimos_envios": envios.select_related("contato").order_by("-data_envio")[:5],
    }
    return render(request, "contacts/painel.html", contexto)


# [10] Negócio 2 — Importar contatos por planilha CSV
@login_required
def importar_contatos(request):
    resultado = None
    if request.method == "POST":
        form = ImportarContatosForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                resultado = importar_contatos_csv(form.cleaned_data["arquivo"], request.user)
            except PlanilhaInvalida as erro:
                messages.error(request, str(erro))
            else:
                messages.success(request, f"{resultado['importados']} contato(s) importado(s).")
    else:
        form = ImportarContatosForm()
    return render(request, "contacts/importar_contatos.html", {"form": form, "resultado": resultado})


# [11] Negócio 3 — Criar envios em lote (um por contato selecionado, status "pendente")
@login_required
def disparar_envios(request):
    if request.method == "POST":
        form = DisparoForm(request.POST, usuario=request.user)
        if form.is_valid():
            contatos = form.cleaned_data["contatos"]
            Envio.objects.bulk_create([
                Envio(
                    contato=c,
                    assunto=form.cleaned_data["assunto"],
                    corpo=form.cleaned_data["corpo"],
                    status="pendente",
                )
                for c in contatos
            ])
            messages.success(request, f"{len(contatos)} envio(s) criado(s) com status pendente.")
            return redirect("envio_list")
    else:
        form = DisparoForm(usuario=request.user)
    return render(request, "contacts/disparar_envios.html", {"form": form})
