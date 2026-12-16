# gserelic.com — ES & BI

Sitio institucional de ES & BI y portal privado de clientes (`/portal/`), en Django 5.2.

| App | Qué hace |
|---|---|
| `cuentas` | Usuario con **correo como identificador** (sin username). |
| `sitio` | Web pública: inicio, quiénes somos, servicios (carrusel con ventanas "Conocer más"), proyectos, contacto, página personal `/cv/`, `robots.txt`, `sitemap.xml`. |
| `portal` | Login por correo y contraseña, protección contra fuerza bruta (django-axes) y **paquetes** (dashboards y sitios estáticos) privados por organismo. |
| `datos` | Pestaña **DATOS** (`/datos/`): muestra sin login los paquetes del portal marcados como públicos, más la franja de aviso de Inicio. No tiene modelos: usa `portal.Paquete`. |
| `cfi_matriz` | *(Paso 3, pendiente)* App de carga de datos del CFI, con base propia. |

El admin está en **`/gestion/`** (no en `/admin/`).

## Variables de entorno

| Variable | Producción (Render) | Descripción |
|---|---|---|
| `DJANGO_SECRET_KEY` | **obligatoria** | Clave larga y aleatoria. Generar con `python -c "import secrets; print(secrets.token_urlsafe(50))"`. |
| `DJANGO_DEBUG` | `0` | `1` solo en local. |
| `DJANGO_ALLOWED_HOSTS` | `www.gserelic.com,gserelic.com` | El host `*.onrender.com` se agrega solo. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://www.gserelic.com,https://gserelic.com` | |
| `HOST_CANONICO` | `www.gserelic.com` | Host oficial del sitio. |
| `REDIRIGIR_A_CANONICO` | `gserelic.com` | Hosts que redirigen (301) al canónico. |
| `DATA_DIR` | `/var/data` | Punto de montaje del disco persistente: bases, archivos subidos y respaldos. |
| `WHATSAPP_NUMERO` | ej. `5493851234567` | Solo dígitos, con código de país (54), 9 y característica sin 0 ni 15. Vacía = sin botones de WhatsApp. |
| `FORMSPREE_ID` | `movwnndw` | Si está definida, el formulario envía por **Formspree** (HTTPS) y no usa SMTP. Funciona también en el plan free. |
| `EMAIL_HOST_USER` | tu cuenta de Gmail | Necesaria para **avisos por correo a clientes** (Formspree solo te escribe a vos). |
| `EMAIL_HOST_PASSWORD` | contraseña de aplicación de Gmail | Ídem. Sin estas dos, los avisos por correo quedan pendientes con un botón para enviarlos desde tu programa de correo. |
| `FIRMA_NOMBRE`, `FIRMA_MATRICULA` | (tienen valor por defecto) | Firma de cartas, avisos y correos. |
| `DEFAULT_FROM_EMAIL` | igual a `EMAIL_HOST_USER` | Remitente de los correos del sitio. |
| `CONTACTO_DESTINATARIOS` | uno o varios correos, separados por coma | Quién recibe los mensajes del formulario. |
| `IP_CLIENTE_ENCABEZADO` | `HTTP_X_FORWARDED_FOR` (defecto) | De dónde sale la IP real del visitante. Confirmar con `/gestion/diagnostico-ip/`. |
| `IP_CLIENTE_PROXIES` | `1` (defecto) | Cuántas IPs contar desde la derecha en `X-Forwarded-For`. |
| `CONTACTO_DESTINATARIOS` | `gserelic@gmail.com` | Recibe la confirmación de cada paquete subido. |
| `RESPALDO_TOKEN` | 40+ caracteres aleatorios | Permite que el script de Windows descargue respaldos. Vacío = deshabilitado. |
| `RESUMEN_TOKEN` | 40+ caracteres aleatorios | Permite que la tarea programada publique el resumen diario (`POST /resumen/api/publicar/`). Vacío = API apagada. |
| `SECURE_HSTS_SECONDS` | `3600` al principio | Subir a `31536000` (1 año) cuando todo esté verificado. |

> **Correo:** con `FORMSPREE_ID` el formulario envía por HTTPS y funciona en cualquier plan. Sin ella usa SMTP,
> y el plan free de Render bloquea los puertos SMTP (25, 465 y 587). Si el envío falla, el sitio muestra un
> aviso y no se cae. Si en Formspree está activada la restricción por dominio, desactivarla: el envío sale
> desde el servidor, no desde el navegador.

## Desarrollo local (Windows, PowerShell)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # completar DJANGO_DEBUG=1; el correo sale por consola
python manage.py migrate
python manage.py createsuperuser   # pide correo y contraseña
python manage.py runserver
```

- Sitio: http://127.0.0.1:8000/ · Portal: http://127.0.0.1:8000/portal/ · Admin: http://127.0.0.1:8000/gestion/
- Tests: `python manage.py test`
- Los datos locales quedan en `datos_locales/` (no se versiona).

## Migración desde el sitio Flask (repositorio ES-BI)

En la PC, dentro del clon del repositorio (PowerShell):

```powershell
cd ES-BI
git checkout main
git pull
git checkout -b migracion-django
git rm -r --quiet app.py Procfile requirements.txt templates static
Expand-Archive ..\gserelic_django.zip -DestinationPath ..\tmp_django
Copy-Item ..\tmp_django\gserelic\* . -Recurse -Force
Remove-Item ..\tmp_django -Recurse -Force
git add .
git commit -m "Migración del sitio de Flask a Django"
git push -u origin migracion-django
```

`main` no se toca: el sitio actual sigue online hasta que se una la rama.

### Servicio de prueba en Render (gratis)

*New → Web Service* → repositorio `ES-BI`, rama **`migracion-django`**, plan **Free**.
Build `bash build.sh`, Start `bash start.sh`, y solo estas variables:
`DJANGO_SECRET_KEY` (una nueva), `FORMSPREE_ID=movwnndw`, y para poder entrar al admin
`DJANGO_SUPERUSER_EMAIL` y `DJANGO_SUPERUSER_PASSWORD` (el plan free no tiene *Shell*; el usuario se crea al arrancar).
Sin disco y sin `HOST_CANONICO`: los datos de prueba se borran en cada deploy, y está bien así.

### Pasar a producción

1. Probar todo en el servicio de prueba.
2. En el servicio actual: plan Starter, disco en `/var/data`, variables de la tabla de arriba y comandos de Build/Start.
3. Unir `migracion-django` en `main` (Pull Request en GitHub). Render despliega solo.
4. Borrar el servicio de prueba.

## Despliegue en Render

Servicio web existente, configurado así:

| Campo | Valor |
|---|---|
| Plan | **Starter** (no se duerme y permite SMTP) |
| Runtime | Python 3 (versión en `.python-version`) |
| Build Command | `bash build.sh` |
| Start Command | `bash start.sh` |
| Disco | 1 GB, montado en `/var/data` |
| Variables | las de la tabla de arriba |

`start.sh` corre las migraciones al arrancar, porque el disco no está disponible durante el build.

**Dominios:** en Render → *Settings → Custom Domains* tienen que estar `www.gserelic.com` y `gserelic.com`,
los dos con certificado verificado. En GoDaddy, los registros DNS que indique Render para cada uno.
El sitio redirige `gserelic.com` → `https://www.gserelic.com`.

**Primer usuario administrador:** en Render → *Shell*: `python manage.py createsuperuser`, o bien definir
`DJANGO_SUPERUSER_EMAIL` y `DJANGO_SUPERUSER_PASSWORD` y redeployar (después borrar esas dos variables).

## Portal: grupos, usuarios y paquetes

Todo se hace en `/gestion/`. La regla es simple: **cada organismo es un grupo**; un usuario ve
los paquetes de sus grupos; el superusuario ve todo.

### Crear un grupo (uno por organismo)
*Autenticación y autorización* → **Grupos** → *Agregar*. Nombre, por ejemplo `DGEyC SDE` o `CFI`.
No hace falta marcar permisos: los grupos solo se usan para decidir quién ve cada paquete.

> Truco: si el nombre del grupo es **igual** al `organismo` de `meta.json` (sin importar mayúsculas),
> el paquete se le asigna solo la primera vez que se sube. `pbg-sde` trae
> `"organismo": "DGEyC Santiago del Estero"`; si el grupo se llama `DGEyC SDE`, hay que asignarlo a mano.

### Alta de un cliente y carta de acceso
1. *Cuentas de usuario* → **Usuarios** → *Agregar*: correo (identificador interno: la persona no lo
   escribe para entrar la primera vez), **tratamiento** (lista: Sr., Sra., Lic., Ing., Arq., Cr., Cra., Dr.,
   Dra., Mg., Prof.; o **Otro…** para escribir uno), **nombre completo** (nombre y apellido), organismo,
   **celular** si lo tenés (formato `+5493854123456`, para avisos por WhatsApp) y su **grupo**.
   **Sin contraseña**: la crea la persona.
2. En su ficha: **Generar carta de acceso** → elegir el tablero → *Generar y descargar PDF*.
   Se descarga `Acceso_<tablero>_<apellido>.pdf` con su enlace personal y el código QR.
3. **Mandá el PDF vos**, desde tu correo. El sistema no lo envía.

**Cómo se nombra a la persona** (una sola regla en todos los textos): con tratamiento, "Cra. María Pérez";
sin tratamiento, "María Pérez". Los textos son neutros en género: "Le damos la bienvenida, …",
"Tablero preparado para …", y el aviso empieza con "Cra. María Pérez:". Abogados y médicos: Dr./Dra.;
contadores: Cr./Cra.

Cómo funciona el enlace (`/portal/acceso/<token>/<tablero>/`):
- **Primera vez:** "Le damos la bienvenida, Lic. …" → crea su contraseña (10+ caracteres) → entra directo al tablero.
  Tiene **7 días** para hacerlo; después el enlace vence y hay que generar otra carta.
- **Siguientes veces:** "Lic. …, ingrese su contraseña." El mismo enlace pide **solo la contraseña**. 5 errores → bloqueo de 1 hora (igual que el login general).
- **Olvidó la contraseña:** generale otra carta marcando **Restablecer la contraseña**. Eso borra la anterior,
  cierra sus sesiones y anula el enlace viejo.
- **Otro tablero para alguien que ya tiene contraseña:** otra carta *sin* marcar Restablecer: entra con la misma
  contraseña. Ojo: cada carta nueva anula el enlace de la anterior (desde el portal ve todos sus tableros igual).
- En la base solo se guarda una huella (SHA-256) del enlace, nunca el enlace. **Si perdés el PDF, generá otro.**
- No se generan cartas para cuentas con acceso al panel (la tuya incluida): se les borraría la contraseña.
- Las direcciones de acceso quedan en los registros (*Logs*) de Render, que solo ves vos.
- El login general (`/portal/ingresar/`, correo + contraseña) sigue funcionando para todos.

Quitar el acceso: desmarcar **Activo** (no borrar: se pierde el registro de último acceso). La columna
**last login** muestra cuándo entró; **contraseña creada** si ya usó la carta.
Bloqueado por intentos fallidos: *Axes → Access attempts* → borrar su registro, o `python manage.py axes_reset`.

### Subir un paquete nuevo
*Portal de clientes* → **Paquetes** → **Subir paquete (.zip)** → elegir el zip → *Subir y publicar*.

El sistema controla que tenga `index.html` y `meta.json`, que no haya rutas con `..`, rutas absolutas
ni enlaces simbólicos, que no pese más de 50 MB descomprimido y que no traiga archivos ejecutables de
servidor (`.py`, `.php`, `.sh`…). Si algo falla, lo dice y no guarda nada.

Después de subirlo, en su ficha: **Grupos con acceso** → pasar el grupo a la derecha → *Guardar*.
Hasta que tenga un grupo, solo lo ve el superusuario.

### Actualizar un paquete (versión nueva)
Subir el zip nuevo igual que arriba (o desde la ficha: **Subir nueva versión (.zip)**). Si el `slug`
de `meta.json` ya existe, se publica la versión nueva y **la anterior queda en el historial** (abajo
en la ficha). Los grupos asignados se conservan. `meta.json` manda: título, estado, versión, fecha y
descripción se actualizan con lo que traiga.

**Avisar a los clientes:** al subir la versión nueva, marcá **Notificar a los usuarios asignados**.
Se arma un aviso por cada usuario activo de los grupos del tablero (no administradores):
- **con celular → WhatsApp:** en *Avisos de actualización*, botón **Enviar por WhatsApp**: abre tu WhatsApp con el
  mensaje escrito; vos tocás enviar. Se registra el clic (WhatsApp no confirma lectura).
- **sin celular → correo automático** desde tu Gmail (requiere `EMAIL_HOST_USER` y `EMAIL_HOST_PASSWORD`).
  Sin esas variables, queda pendiente con un botón **Enviar por correo** que abre tu programa de correo.
- Acciones: *Marcar como enviado* y *Reintentar el correo*.
- El aviso lleva el enlace del visor (`/portal/tablero/<tablero>/`), **nunca** el enlace personal: si la persona no
  tiene sesión abierta, el portal le pide el ingreso.
- No se usa ninguna automatización de WhatsApp ni la API de WhatsApp Business (términos de uso y costo).

**Confirmación para vos:** cada vez que subís un paquete (nuevo o versión) te llega un correo
"Tablero disponible: …" a `CONTACTO_DESTINATARIOS` (por SMTP, o por Formspree si no hay SMTP).
Si falla, la carga igual se completa y el panel lo avisa.

**Textos editables** (cartas, avisos, confirmación): `templates/portal/mensajes/*.txt`.
**Firma manuscrita** (solo en la carta PDF, 4,5 cm de ancho, sobre el nombre): se sube en
**`/gestion/firma/`** (solo superusuario), PNG con fondo transparente. Se guarda en el disco privado
(`DATA_DIR/firma.png`): **nunca en `static/` ni en el repositorio**, que son públicos. Entra en los respaldos.
Si no hay firma cargada, la carta sale solo con el texto. En tu PC, para probar: copiala a `datos_locales\firma.png`.
**Dentro de cada PDF va una copia degradada a propósito** (220 px de ancho, unos 125 ppp; sin transparencia, sobre
fondo blanco; JPEG comprimido): se ve bien en la carta, pero si alguien la extrae del PDF no sirve para pegarla
en otro documento. El original solo queda en el disco privado. Ajustable en `portal/carta.py`
(`FIRMA_PDF_ANCHO_PX`, `FIRMA_PDF_CALIDAD_JPEG`).

**Volver a una versión anterior:** *Versiones de paquetes* → tildar la versión → acción
*Volver a esta versión* → *Ir*.

### Despublicar, cambiar estado o borrar
- **Despublicar** (ocultarlo sin borrarlo): en la ficha, desmarcar **Publicado**; o en la lista,
  tildar y elegir la acción *Despublicar*. El superusuario lo sigue viendo, con la etiqueta *No publicado*.
- **Cambiar el estado** (borrador / en revisión / aprobado) sin subir otro zip: campo **Estado** en la ficha.
- **Borrar**: botón *Eliminar* de la ficha. Borra también sus archivos del disco (todas las versiones).

### Cómo se sirve (para la próxima persona que toque el código)
- `/portal/` grilla · `/portal/tablero/<slug>/` página con el iframe, descargas y pantalla completa ·
  `/portal/ver/<slug>/` y `/portal/ver/<slug>/<ruta>` archivos del paquete.
- Cada archivo pasa por la vista protegida: sin sesión → login; grupo incorrecto → 404 (no revela que existe).
- Solo se sirven `.html .js .css .json .woff2 .png .jpg .jpeg .svg` y, como descarga, `.xlsx .pdf .csv`.
  Cualquier otra extensión da 404 (por eso las licencias `.txt` de un paquete no se sirven).
- Los archivos de paquetes llevan su propia CSP (`config/middleware.py`, `CSP_PAQUETES`) y
  `Cache-Control: private, max-age=300`. El resto del sitio mantiene la CSP estricta.
- **Los zips de paquetes nunca van al repositorio** (es público): `.gitignore` excluye `*.zip`.
  Para probar con el paquete real: `PAQUETE_REAL=C:\ruta\pbg-sde.zip python manage.py test portal`.

## Datos de libre acceso (/datos/)

Un paquete del portal puede mostrarse **sin iniciar sesión** en la pestaña **DATOS** del sitio.

**Publicar uno:** admin → *Paquetes* → el paquete → marcar **Libre acceso en /datos/** → *Guardar*. No hace falta
volver a subir el zip. Para sacarlo, desmarcar la casilla (o *Publicado*). En la lista hay una columna y un filtro
**Público**. Una versión nueva del mismo paquete conserva la marca.

**Qué ve el visitante**
- `/datos/` listado en tarjetas (404 si no hay ningún paquete público y publicado; en ese caso la pestaña tampoco aparece) ·
  `/datos/<slug>/` visor con el dashboard en un iframe · `/datos/ver/<slug>/<ruta>` archivos del paquete.
- **Sin descargas:** solo `.html .js .css .json .woff2 .png .jpg .jpeg .svg`. `.xlsx`, `.pdf`, `.csv` y todo lo que esté
  en `descargas/` dan 404. Un paquete privado o despublicado da 404 en las tres rutas (aunque haya sesión de admin).
- **Todo archivo permitido fuera de `descargas/` queda accesible por su URL** (incluidos `meta.json` y los `.json` de datos):
  no poner en un paquete público nada que no deba verse. Lo que sea solo para clientes va en `descargas/` (que acá da 404).
- **Fecha de actualización** = campo `fecha` del `meta.json` de la versión vigente (la fija quien arma el dashboard).
- **Pastilla "Nuevo"** en el menú y **franja de aviso** en Inicio ("Nuevos datos: … · Ver ahora →") mientras el último
  paquete público tenga `DIAS_AVISO_DATOS` días o menos (`config/settings.py`, 15). La franja se cierra con la ×
  (`static/sitio/js/aviso_datos.js`, recuerda la fecha en `localStorage`) y vuelve a aparecer con una versión más nueva.

**Seguridad (importante para el dashboard):** los archivos de `/datos/ver/` llevan la CSP de paquetes más
`sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox` (`CSP_DATOS_PUBLICOS`, en `config/middleware.py`), sin
`allow-same-origin`. Así, aunque Gonzalo tenga abierta la sesión del admin, el dashboard no puede usarla. Consecuencias:
el dashboard **no puede usar `localStorage`, `fetch` ni formularios**, y las fuentes `.woff2` se sirven con
`Access-Control-Allow-Origin: *` (con `sandbox` el origen es opaco y sin eso el navegador las rechaza). Si algún día las
tipografías no cargan, revisar esto antes de quitar el `sandbox`.

## Informes semanales y novedades (/novedades/)

Órdenes O-005 y O-005b. Dos series de informes en PDF: «Novedades de la semana» (Santiago del Estero) y
«Fragilidad financiera» (Índice de Fragilidad). Se cargan a mano, sin tocar el código:

1. Admin → **Informes semanales** → Agregar: serie, título, fecha, resumen (hasta 280 caracteres), el PDF
   (hasta 5 MB) y, si hay, la miniatura PNG 1200×630. **Publicado** marcado → Guardar.
2. Si el informe es de un tablero de /datos/ (por ejemplo el del Índice de Fragilidad), elegirlo en
   **Tablero relacionado**: el visor de ese tablero muestra el botón «Descargar informe».

Dónde aparece: tarjeta en la portada, arriba del pliegue y debajo de la franja de datos nuevos (el más
reciente con «Descargar PDF» y los 3 anteriores); /novedades/ (archivo por mes, de a 12); y una página por
informe con botones para compartir por WhatsApp y Facebook. La pastilla «Nuevo» dura 7 días.

Los PDF viven en el disco de datos (`DATA_DIR/informes/`), no en el repositorio ni en /media/; solo se
sirven por `/novedades/<slug>/descargar/`. Contador propio, sin IP ni cookies nuevas: descargas, vistas y
compartidos en el admin (no cuenta bots ni dos descargas de la misma sesión en 30 minutos). Para mostrar las
descargas al público: `MOSTRAR_CONTADOR_NOVEDADES=1`.

## Resumen económico diario (/resumen/)

Una página por día hábil en `/resumen/AAAA-MM-DD/`, el archivo en `/resumen/` (de a 20, por mes) y
`/resumen/hoy/`, que siempre lleva al último. Aparece en el menú (RESUMEN DIARIO), en una franja arriba de la
portada y en el `sitemap.xml`. Cada página lleva título y descripción para Google, `canonical`, Open Graph y
datos estructurados `NewsArticle`, firmada con `FIRMA_NOMBRE`.

**Cómo se carga.** Lo publica una tarea programada (lunes a viernes, 7:00) con un POST JSON:

```
POST /resumen/api/publicar/
Authorization: Bearer <RESUMEN_TOKEN>
{"fecha": "2026-12-16", "titulo": "...", "descripcion": "...", "contenido": "Markdown...",
 "version_corta": "texto para redes", "notas_revision": "datos sin verificar", "publicado": true}
```

`fecha` es opcional (hoy). Si ya hay un resumen de esa fecha, se reemplaza: para corregir, se vuelve a
enviar. También se puede cargar o corregir a mano en Admin → **Resúmenes diarios**.

- `contenido` va en Markdown (subtítulos `##`, viñetas, tablas, recuadros `>`). Se guarda convertido a HTML
  limpio: no pasan scripts, estilos ni imágenes. Un `#` del texto baja a subtítulo (el título lo pone la página).
- `version_corta` y `notas_revision` **no se publican**: quedan en el admin para copiar a redes y revisar.
- Un resumen con fecha futura o sin **Publicado** no se ve.

### Indicadores clave (cuadro y gráficos)

Cada resumen y la portada de /resumen/ muestran un cuadro con dólar oficial, inflación mensual e interanual,
deuda bruta en dólares, riesgo país, desempleo, salario promedio en canastas básicas y pobreza de personas:
último dato, el que «recibió» Milei (último dato de un período cerrado antes del 10/12/2023), la variación y
el último valor parecido **antes** de esa fecha. El dólar se compara en términos reales (deflactado por el
IPC). Debajo van los gráficos desde 2019 (SVG generado en el servidor, sin JavaScript). Código:
`resumen/indicadores.py`; series en Admin → **Series de indicadores**.

- **Automáticas**: dólar A3500, inflación (BCRA), riesgo país (ArgentinaDatos), desempleo, pobreza y
  salario/CBT (datos.gob.ar). Se actualizan con `POST /resumen/api/indicadores/` y `{"actualizar": true}`
  (lo hace la tarea de las 7:00) o con `python manage.py actualizar_indicadores`.
- **Deuda bruta**: el sitio de Finanzas no responde fuera de la Argentina, así que se carga a mano:
  `{"serie": "deuda-bruta", "puntos": [["2026-11-30", 491000.5]]}` en la misma API. La serie 2019-oct 2026
  viene en `resumen/datos/deuda-bruta.json` y se carga sola la primera vez.

## Mensajes del formulario de contacto

Cada mensaje se **guarda primero** en la base y **después** se intenta el aviso por correo
(Formspree o SMTP). Si el aviso falla, el visitante igual ve "Mensaje enviado" y el mensaje no se pierde.

`/gestion/` → *Sitio público* → **Mensajes de contacto**:
- Los no leídos se filtran con *Por leído → No*. Abrir un mensaje lo marca como leído.
- La columna *aviso por correo enviado* muestra si te llegó el correo. Si no, el campo *error del aviso*
  dice por qué (por ejemplo, el motivo que da Formspree).
- Acción **Reintentar el aviso por correo**: seleccionar mensajes → elegir la acción → *Ir*.

Conviene entrar a revisar cada tanto, sobre todo hasta confirmar que los avisos llegan bien.
Los mensajes tienen datos personales de quien escribe: borrar los que ya no hagan falta.

## Fichas de proyectos (sitio público)

`/gestion/` → *Proyectos*: título, organismo, año, resumen opcional, imagen y texto alternativo.
Solo se muestran las marcadas como **Publicado**. Si no hay ninguna, la sección no aparece.
**No cargar datos sensibles**: esto es público.

## Respaldos

Hay dos capas, y la segunda es la que protege si se pierde el disco de Render.

**1. Snapshots de Render (automáticos).** Render hace un snapshot del disco cada 24 horas y lo guarda
al menos 7 días. Se restaura desde *Disks* en el panel del servicio, pero solo el disco **completo**:
todo lo que cambió después del snapshot se pierde. Sirve ante un error reciente, no como archivo
histórico, y vive en la misma plataforma.

**2. Copia fuera de Render (la hacés vos).** `/gestion/respaldo/` genera un `.tar.gz` consistente
(bases SQLite copiadas con la API de backup, imágenes públicas y paquetes privados) y lo descarga.

- **A mano:** entrar al admin como superusuario y abrir `https://www.gserelic.com/gestion/respaldo/`.
- **Automático en Windows:** `scripts\descargar_respaldo.ps1`.
  1. Generar un token: `python -c "import secrets; print(secrets.token_urlsafe(40))"`.
  2. Cargarlo en Render como `RESPALDO_TOKEN`.
  3. En la PC, una sola vez:
     `[Environment]::SetEnvironmentVariable("GSERELIC_RESPALDO_TOKEN", "<token>", "User")`
  4. Probar: `powershell -ExecutionPolicy Bypass -File scripts\descargar_respaldo.ps1`
     (guarda en `Documentos\Respaldos_gserelic`, conserva los 12 últimos).
  5. Programador de tareas → *Crear tarea básica* → semanal → *Iniciar un programa*:
     `powershell.exe` con argumentos `-ExecutionPolicy Bypass -File "C:\ruta\ES-BI\scripts\descargar_respaldo.ps1"`.

Además, `python manage.py respaldar` (desde *Shell* en Render) crea el mismo archivo en
`DATA_DIR/respaldos/` y conserva los 5 últimos. Ese queda en el mismo disco: no reemplaza la copia externa.

**El respaldo contiene datos personales** (correos y celulares de clientes, Ley 25.326): tratalo como
confidencial y no lo guardes en carpetas compartidas ni sincronizadas con otras personas.

**Restaurar:** descomprimir el `.tar.gz`; `bases/db.sqlite3` va a `DATA_DIR/`, y `media_publica/` y
`paquetes_privados/` a `DATA_DIR/` con el mismo nombre.

## Seguridad

**IP del visitante y bloqueo por intentos fallidos.** El bloqueo es por usuario + IP. La IP se toma del
último proxy de confianza contando desde la derecha de `X-Forwarded-For` (lo de la izquierda lo puede
inventar el cliente). Después de cada cambio de infraestructura, entrar como superusuario a
`/gestion/diagnostico-ip/` y verificar que la IP calculada coincida con tu IP pública.
Si no coincide, ajustar `IP_CLIENTE_ENCABEZADO` / `IP_CLIENTE_PROXIES` según lo que muestre esa página.

**Riesgo aceptado: los paquetes corren con la sesión del usuario.** Los dashboards se muestran en un
iframe del **mismo origen** y ejecutan JavaScript inline. Un paquete malicioso podría actuar con la
sesión de quien lo mira: leer otras páginas del portal y, si quien lo mira es **superusuario**, usar
el admin. Es aceptable mientras **solo se suban paquetes propios** (los arma el Claude de dashboards y
los subís vos). Recomendación práctica: revisar cada paquete antes de subirlo y no abrirlo desde el
portal con la sesión de superusuario si viene de otra fuente.
**Si algún día sube paquetes un tercero**, hay que servirlos desde un subdominio aparte
(por ejemplo `paquetes.gserelic.com`), que no comparte la sesión del portal.

## Pendiente

- **Paso 3:** app `cfi_matriz` con base propia.
