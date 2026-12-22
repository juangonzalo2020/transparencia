from pathlib import Path
import ast


archivo = Path("sincronizar_sitpreco.py")

contenido = archivo.read_text(
    encoding="utf-8-sig"
)


# ==========================================
# VERIFICAR ACTUALIZACION PREVIA
# ==========================================

if "--token-stdin" in contenido:

    print("El archivo ya se encuentra actualizado.")

    raise SystemExit(0)


# ==========================================
# AGREGAR PARAMETRO PARA DJANGO
# ==========================================

original = "    argumentos = parser.parse_args()"

nuevo = '''    parser.add_argument(
        "--token-stdin",
        action="store_true",
        help="Recibir el token mediante entrada estandar.",
    )

    argumentos = parser.parse_args()'''


if contenido.count(original) != 1:

    raise RuntimeError(
        "No se encontro el bloque de argumentos."
    )


contenido = contenido.replace(
    original,
    nuevo,
    1
)


# ==========================================
# ACTUALIZAR RECEPCION DEL TOKEN
# ==========================================

original = '''    token = getpass(
        "Ingrese el Bearer Token de SITPRECO: "
    ).strip()'''


nuevo = '''    if argumentos.token_stdin:

        token = sys.stdin.readline(16385).strip()

    else:

        token = getpass(
            "Ingrese el Bearer Token de SITPRECO: "
        ).strip()

    if token.lower().startswith("bearer "):

        token = token[7:].strip()

    if len(token) > 16384:

        logger.error("Longitud de token incorrecta.")

        return 1

    if any(caracter.isspace() for caracter in token):

        logger.error("Formato de token incorrecto.")

        return 1'''


if contenido.count(original) != 1:

    raise RuntimeError(
        "No se encontro el bloque de ingreso del token."
    )


contenido = contenido.replace(
    original,
    nuevo,
    1
)


# ==========================================
# VALIDAR SINTAXIS
# ==========================================

ast.parse(contenido)

print("SINTAXIS CORRECTA")


# ==========================================
# GUARDAR ACTUALIZACION
# ==========================================

archivo.write_text(
    contenido,
    encoding="utf-8"
)


print("=" * 60)
print("ACTUALIZACION FINALIZADA CORRECTAMENTE")
print("=" * 60)
print("Modo manual: HABILITADO")
print("Entrada para Django: HABILITADA")
print("Validacion de registros: CONSERVADA")