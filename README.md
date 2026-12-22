# Plataforma Institucional BI

Proyecto Django para dashboards institucionales y estadisticas SITPRECO.

## Desarrollo local

1. Crear un entorno virtual de Python y activarlo.
2. Instalar dependencias: python -m pip install -r requirements.txt
3. Crear el archivo .env a partir de .env.example, con valores autorizados.
4. Preparar la base PostgreSQL y los esquemas del proyecto de forma controlada.
5. Ejecutar python manage.py check.

No usar credenciales ni datos de produccion para las pruebas.
Las migraciones y los scripts SQL se deben revisar antes de ejecutarlos.
Los archivos operativos, descargas, respaldos y logs se mantienen fuera de Git.
