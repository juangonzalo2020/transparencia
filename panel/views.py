
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect

from dashboards.permisos import (
    obtener_dashboards_autorizados,
    es_administrador,
)


@login_required
def inicio(request):

    if request.user.debe_cambiar_password:

        return redirect(
            'usuarios:cambiar_password'
        )

    dashboards = obtener_dashboards_autorizados(
        request.user
    )

    contexto = {
        'dashboards': dashboards,
        'total_dashboards': dashboards.count(),
        'es_administrador': es_administrador(
            request.user
        ),
    }

    return render(
        request,
        'panel/inicio.html',
        contexto
    )
