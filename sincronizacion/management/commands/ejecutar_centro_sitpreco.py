"""Orquestación de las cargas existentes. No almacena tokens."""
import os
import re
import subprocess
import sys
from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from sincronizacion.models import SincronizacionSITPRECO
from sincronizacion.servicios import MODULOS, actualizar, preparar_resultados

BASE_DIR = Path(settings.BASE_DIR)
SCRIPTS = {
    "funcionarios": "sincronizar_sitpreco.py",
    "denuncias": "sincronizar_denuncias_sitpreco.py",
    "admin": "sincronizar_denuncias_admin.py",
}
PATRON_PROGRESO = re.compile(
    r"(PUBLICOS|FINANCIEROS) \| Descargados: (\d+) de (\d+)"
)
PATRON_FINAL = re.compile(r"(Publicos|Financieros) descargados: (\d+)")


def ultima_carga(modulo):
    # Consultas fijas, sin datos personales. Se verifica una nueva
    # carga confirmada en PostgreSQL, además del código de salida.
    if modulo == "denuncias":
        sql = """
          SELECT id, cantidad_registros
          FROM sitpreco.reporte_denuncias_cargas
          ORDER BY fecha_importacion DESC, id DESC LIMIT 1
        """
    elif modulo == "admin":
        sql = """
          SELECT id, cantidad_registros
          FROM sitpreco.denuncias_admin_cargas
          WHERE tipo = 'DENUNCIAS'
          ORDER BY fecha_importacion DESC, id DESC LIMIT 1
        """
    else:
        raise ValueError("Módulo incorrecto")
    with connection.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchone()


@sensitive_variables("token", "entrada", "linea", "proceso")
def ejecutar_modulo(codigo, modulo, token, permitir_diferencia):
    ruta = BASE_DIR / SCRIPTS[modulo]
    if not ruta.is_file():
        return False, None, "No se encontró el script de sincronización."

    anterior = None
    if modulo != "funcionarios":
        # Si no se puede comprobar el historial, no se inicia la carga.
        try:
            anterior = ultima_carga(modulo)
        except Exception:
            return False, None, "No se pudo consultar el historial de cargas."

    comando = [sys.executable, "-u", str(ruta), "--aplicar", "--token-stdin"]
    if modulo == "funcionarios" and permitir_diferencia:
        comando.append("--permitir-diferencia-publicos")
    # No se autoriza conciliación ni eliminación automática en administración.
    entorno = os.environ.copy()
    entorno["PYTHONIOENCODING"] = "utf-8"
    publicos = financieros = 0
    confirmado = diferencia = False
    mensaje = "La carga no fue confirmada; revise el historial antes de reintentar."
    fase = ""

    def avance(nueva_fase, **campos):
        nonlocal fase
        if nueva_fase == fase and not campos:
            return
        fase = nueva_fase
        try:
            actualizar(codigo, fase=f"{MODULOS[modulo]}: {fase}", **campos)
        except Exception:
            # No se interrumpe un importador que podría estar en una
            # transacción solo por un fallo del monitor web.
            pass

    avance("Iniciando descarga")
    try:
        with subprocess.Popen(
            comando, cwd=str(BASE_DIR),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", env=entorno, shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as proceso:
            try:
                with proceso.stdin as entrada:
                    entrada.write(token + "\n")
                    entrada.flush()
            except OSError:
                mensaje = "No se pudo confirmar la entrega del token."

            # Solo se interpretan patrones conocidos; nunca se guarda
            # stdout/stderr crudo ni se muestra en el navegador.
            for linea in proceso.stdout:
                if modulo == "funcionarios":
                    progreso = PATRON_PROGRESO.search(linea)
                    if progreso:
                        tipo, recibidos, total = progreso.groups()
                        recibidos, total = int(recibidos), int(total)
                        if tipo == "PUBLICOS":
                            publicos = recibidos
                            avance(
                                "Descargando funcionarios públicos",
                                publicos_api=total, publicos_recibidos=recibidos,
                                publicos_faltantes=max(total-recibidos, 0),
                            )
                        else:
                            financieros = recibidos
                            avance(
                                "Descargando funcionarios financieros",
                                financieros_api=total, financieros_recibidos=recibidos,
                                financieros_faltantes=max(total-recibidos, 0),
                            )
                    final = PATRON_FINAL.search(linea)
                    if final:
                        tipo, cantidad = final.groups()
                        if tipo == "Publicos":
                            publicos = int(cantidad)
                        else:
                            financieros = int(cantidad)
                    if "BASE DE DATOS ACTUALIZADA CORRECTAMENTE." in linea:
                        confirmado = True
                    if "BASE DE DATOS ACTUALIZADA CON DESCARGA PARCIAL AUTORIZADA." in linea:
                        confirmado = True
                        diferencia = True
                mayus = linea.upper()
                if (
                    "ACTUALIZANDO POSTGRESQL" in mayus
                    or "INICIANDO ACTUALIZACION DE POSTGRESQL" in mayus
                    or "FASE 4:" in mayus
                ):
                    avance("Actualizando PostgreSQL")
                elif "VALIDANDO INFORMACION" in mayus or "VALIDANDO INFORMACIÓN" in mayus:
                    avance("Validando información")
                elif "FASE 2:" in mayus and modulo == "admin":
                    avance("Descargando entidades administrativas")

                if (
                    "TOKEN VENCIDO O ACCESO NO AUTORIZADO" in mayus
                    or re.search(r"\bHTTP\s*:?\s*(401|403)\b", mayus)
                ):
                    mensaje = "Token vencido o acceso no autorizado."
                elif "DESCARGA INCOMPLETA" in mayus:
                    mensaje = "La descarga no superó la validación de integridad."
                elif modulo == "admin" and "DIFERENCIA EN SITPRECO_ADMIN_PRIVADO." in mayus:
                    mensaje = "Diferencias de relaciones administrativas; requiere revisión."

            salida = proceso.wait()
    except Exception:
        return False, None, "Error de ejecución; revise el historial antes de reintentar."

    if salida != 0:
        return False, None, mensaje

    if modulo == "funcionarios":
        if not confirmado:
            return False, None, mensaje
        actualizar(
            codigo, publicos_recibidos=publicos,
            financieros_recibidos=financieros,
            diferencia_autorizada=diferencia,
        )
        return True, publicos + financieros, (
            "Actualización confirmada con diferencia autorizada."
            if diferencia else "Actualización confirmada."
        )

    try:
        nueva = ultima_carga(modulo)
    except Exception:
        return False, None, "Proceso terminado; no se pudo verificar la carga en PostgreSQL."

    if nueva is None or nueva == anterior or (anterior and nueva[0] == anterior[0]):
        return False, None, "No se encontró una nueva carga confirmada en PostgreSQL."
    return True, int(nueva[1]), "Actualización confirmada en PostgreSQL."


class Command(BaseCommand):
    help = "Ejecuta los módulos seleccionados de SITPRECO en segundo plano."

    def add_arguments(self, parser):
        parser.add_argument("codigo")
        parser.add_argument("--permitir-diferencia-publicos", action="store_true")

    @sensitive_variables("token", "args", "options")
    def handle(self, *args, **options):
        try:
            codigo = UUID(options["codigo"])
        except ValueError:
            raise CommandError("Código incorrecto.") from None

        reservado = SincronizacionSITPRECO.objects.filter(
            codigo=codigo, estado="EN_CURSO",
            fase="Preparando sincronización",
        ).update(fase="Validando token", fecha_actualizacion=timezone.now())

        if reservado != 1:
            raise CommandError("La tarea no existe o ya fue iniciada.")

        token = None
        resultados = {}
        total = 0
        try:
            registro = SincronizacionSITPRECO.objects.get(codigo=codigo)
            modulos = registro.modulos
            if (
                not isinstance(modulos, list) or not modulos
                or any(m not in SCRIPTS for m in modulos)
                or len(set(modulos)) != len(modulos)
                or ("admin" in modulos and modulos != ["admin"])
                or (options["permitir_diferencia_publicos"] and "funcionarios" not in modulos)
            ):
                raise ValueError("Selección incorrecta.")
            resultados = preparar_resultados(modulos)
            token = sys.stdin.readline(16385).strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", token) or len(token) > 16384:
                raise ValueError("Token incorrecto.")

            # La misma fila EN_CURSO permanece reservada durante
            # TODAS las cargas: no se libera el bloqueo entre módulos.
            for modulo in modulos:
                resultados[modulo].update(estado="EN_CURSO", mensaje="Procesando")
                if actualizar(codigo, fase=MODULOS[modulo], resultados=resultados) != 1:
                    raise RuntimeError("La tarea ya no está reservada.")

                try:
                    ok, cantidad, mensaje = ejecutar_modulo(
                        codigo, modulo, token, options["permitir_diferencia_publicos"]
                    )
                except Exception:
                    ok, cantidad, mensaje = False, None, (
                        "No se pudo confirmar el resultado. Revise el historial."
                    )

                resultados[modulo].update(
                    estado="EXITOSA" if ok else "ERROR",
                    cantidad=cantidad,
                    mensaje=mensaje,
                )
                if ok and cantidad is not None:
                    total += cantidad
                if actualizar(codigo, resultados=resultados, total_procesados=total) != 1:
                    raise RuntimeError("La tarea ya no está reservada.")

            exitosos = sum(r["estado"] == "EXITOSA" for r in resultados.values())
            todos = exitosos == len(modulos)
            actualizar(
                codigo, estado="EXITOSA" if todos else "ERROR",
                fase="Finalizado",
                mensaje=(
                    f"{exitosos} de {len(modulos)} módulos actualizados correctamente."
                    if todos or exitosos else "No se confirmó ningún módulo."
                ),
                total_procesados=total, resultados=resultados,
                fecha_fin=timezone.now(),
            )

        except Exception:
            for r in resultados.values():
                if r["estado"] in ("PENDIENTE", "EN_CURSO"):
                    r.update(
                        estado="ERROR",
                        mensaje="No finalizado o no confirmado; revise antes de reintentar."
                    )
            actualizar(
                codigo, estado="ERROR", fase="Finalizado",
                mensaje="No se completó el centro de sincronización. Revise el historial.",
                resultados=resultados, total_procesados=total,
                fecha_fin=timezone.now(),
            )
        finally:
            token = None
