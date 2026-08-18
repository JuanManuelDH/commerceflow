# CommerceFlow

Aplicación de escritorio para centralizar información comercial de una operación de e-commerce y convertirla en decisiones de pricing, rentabilidad y gestión de inventario.

El proyecto integra datos de stock, costos, ventas y logística; permite analizar rentabilidad por producto, estimar precios de publicación para Mercado Libre y generar listas comerciales exportables.

> Los datos utilizados en demostraciones y capturas son ficticios. Este repositorio no incluye información operativa, de clientes ni credenciales.

## Funcionalidades

* Cálculo de precios de publicación para Mercado Libre.
* Consideración de costo, comisión, IVA, cuotas y envío.
* Estimación de rentabilidad y monto neto recibido por venta.
* Análisis de stock, costos, ventas y capital inmovilizado.
* Importación de archivos de trabajo.
* Exportación de listas comerciales a Excel y PDF.
* Base de datos local para la gestión de información.

## Tecnologías

* Python 3.11 o superior
* PySide6
* pandas
* SQLite
* OpenPyXL
* ReportLab

## Ejecutar localmente

1. Clonar el repositorio.

2. Crear y activar un entorno virtual.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

3. Instalar las dependencias.

```powershell
pip install -r requirements.txt
```

4. Ejecutar la aplicación.

```powershell
python main.py
```

## Tests

La suite utiliza `unittest`, incluido en la biblioteca estándar de Python:

```powershell
python -m unittest discover -s tests -v
```

## Estructura del proyecto

```text
app/
├── assets/     # Recursos visuales incluidos con la aplicación
├── core/       # Lógica de precios y cálculos fiscales
├── services/   # Importación, persistencia y exportación de archivos
└── ui/         # Interfaz de escritorio

data/           # Base local creada automáticamente e ignorada por Git
exports/        # Archivos generados localmente (ignorados por Git)
main.py         # Punto de entrada de la aplicación
```

## Privacidad y datos locales

El repositorio no incluye datos operativos, información de clientes ni credenciales. La aplicación crea automáticamente una base SQLite local dentro de `data/`, cuyo contenido está ignorado por Git. Cada usuario debe importar sus propios archivos de stock, costos, logística y ventas para utilizar las funciones de análisis.

## Contexto

CommerceFlow surgió a partir de una necesidad operativa concreta: conectar información que normalmente se encuentra dispersa entre ERP, stock, costos, ventas y reglas de marketplace para responder preguntas comerciales simples, pero críticas:

* ¿Cuál es el precio de publicación que sostiene el margen objetivo?
* ¿Cuánto se recibe realmente después de comisiones, impuestos, cuotas y envío?
* ¿Qué productos inmovilizan capital o requieren una decisión comercial?

El foco no es solo calcular un precio, sino hacer visible la lógica comercial detrás de cada decisión.
