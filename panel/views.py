from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect

from dashboards.permisos import (
    obtener_dashboards_autorizados,
    es_administrador,
)


# ==========================================
# DASHBOARDS SITPRECO
# ==========================================

CODIGO_ESTADISTICAS = "estadisticas-denuncias-sitpreco"

CODIGO_SEGUIMIENTO = "seguimiento-denuncias-sitpreco"

CODIGOS_SITPRECO = {
    CODIGO_ESTADISTICAS,
    CODIGO_SEGUIMIENTO,
}


# ==========================================
# AGRUPAR DASHBOARDS PARA EL PANEL
# ==========================================

def agrupar_dashboards(dashboards):

    dashboards = list(dashboards)

    codigos_autorizados = {
        dashboard.codigo
        for dashboard in dashboards
    }

    puede_ver_seguimiento = (
        CODIGO_SEGUIMIENTO in codigos_autorizados
    )

    puede_ver_estadisticas = (
        CODIGO_ESTADISTICAS in codigos_autorizados
    )

    resultado = []

    sitpreco_agregado = False

    for dashboard in dashboards:

        if dashboard.codigo not in CODIGOS_SITPRECO:

            resultado.append(dashboard)

            continue

        if sitpreco_agregado:

            continue

        # Priorizar seguimiento cuando el usuario
        # tenga autorizadas ambas opciones.

        codigo_acceso = (
            CODIGO_SEGUIMIENTO
            if puede_ver_seguimiento
            else CODIGO_ESTADISTICAS
        )

        resultado.append({

            "codigo": codigo_acceso,

            "nombre": "Denuncias SITPRECO",

            "categoria": "Transparencia institucional",

            "descripcion": (
                "Seguimiento, análisis estadístico "
                "y territorial de denuncias registradas "
                "en SITPRECO."
            ),

            "icono": "bi-clipboard-data",

            "orden": dashboard.orden,

            "activo": True,

            "puede_ver_seguimiento": (
                puede_ver_seguimiento
            ),

            "puede_ver_estadisticas": (
                puede_ver_estadisticas
            ),

        })

        sitpreco_agregado = True

    return resultado


# ==========================================
# PANEL PRINCIPAL
# ==========================================

@login_required
def inicio(request):

    if request.user.debe_cambiar_password:

        return redirect(
            "usuarios:cambiar_password"
        )

    dashboards_autorizados = (
        obtener_dashboards_autorizados(
            request.user
        ).order_by("orden", "id")
    )

    dashboards = agrupar_dashboards(
        dashboards_autorizados
    )

    contexto = {

        "dashboards": dashboards,

        "total_dashboards": len(dashboards),

        "es_administrador": es_administrador(
            request.user
        ),

    }

    return render(

        request,

        "panel/inicio.html",

        contexto

    )