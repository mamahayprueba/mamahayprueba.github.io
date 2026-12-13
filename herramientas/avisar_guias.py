"""Manda un aviso (notificación del teléfono) cuando se suben guías nuevas.

Lo corre GitHub solo, cada vez que alguien sube archivos a la carpeta guias/.
Si el mensaje del commit dice "sin aviso", no manda nada.
"""
import json, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

CURSO = {"1-basico": "1st Grade", "2-basico": "2nd Grade", "3-basico": "3rd Grade", "4-basico": "4th Grade", "5-basico": "5th Grade"}
MATERIA = {"lenguaje": "Lenguaje", "matematicas": "Math", "ciencias": "Science", "historia": "Social Studies", "ingles": "English"}
EXT = re.compile(r"\.(pdf|docx?|pptx?|xlsx?|jpe?g|png)$", re.I)
SEGURO = "-_.!~*'()"   # lo mismo que encodeURIComponent de la página

antes, despues = os.environ["ANTES"], os.environ["DESPUES"]
sitio = os.environ["SITIO"].rstrip("/") + "/"
app_id = os.environ.get("ONESIGNAL_APP_ID", "").strip()
_clave = os.environ.get("ONESIGNAL_API_KEY", "")
# La clave pegada en GitHub puede traer más texto (nombre, saltos de línea, espacios).
# Se buscan las claves de OneSignal ("os_v2_...") dentro de lo guardado; si no hay, se usa todo sin espacios.
# Candidatas: claves "os_v2_..." y, si no hay, cada palabra larga de lo guardado (claves antiguas).
candidatas = re.findall(r"os_v2_[A-Za-z0-9_]+", _clave)
candidatas += [t for t in re.split(r"[\s:=\"']+", _clave) if len(t) >= 20]
candidatas.append("".join(_clave.split()))
candidatas = list(dict.fromkeys(c for c in candidatas if c))
clave = candidatas[0] if candidatas else ""
# Revisión sin mostrar la clave: largo de cada línea guardada
print(f"Clave: {len(_clave.splitlines())} línea(s), largos {[len(l.strip()) for l in _clave.splitlines()]}; claves os_v2_ adentro: {sum(c.startswith('os_v2_') for c in candidatas)}; candidatas: {len(candidatas)}")

if "sin aviso" in os.environ.get("MENSAJE", "").lower():
    print("El commit dice 'sin aviso': no se manda nada."); sys.exit(0)
if not app_id or not clave:
    print("Falta el App ID o la clave de OneSignal: no se manda nada."); sys.exit(0)
if not antes or set(antes) == {"0"}:
    print("Rama nueva: no se manda nada."); sys.exit(0)

salida = subprocess.run(["git", "diff", "--name-only", "--diff-filter=A", "-z", antes, despues, "--", "guias/"],
                        capture_output=True, check=True).stdout.decode("utf-8")
guias = []
for ruta in filter(None, salida.split("\0")):
    p = ruta.split("/")
    if len(p) not in (4, 5) or p[0] != "guias":
        continue
    curso, materia = CURSO.get(p[1].lower()), MATERIA.get(p[2].lower())
    if not curso or not materia or not EXT.search(p[-1]):
        continue
    titulo = EXT.sub("", p[-1])
    m = re.match(r"^\d{4}-\d{2}-\d{2}[\s_-]*(.*)$", titulo)
    if m and m.group(1):
        titulo = m.group(1)
    titulo = re.sub(r"\s+", " ", re.sub(r"_+", " ", titulo)).strip()
    if titulo.isupper():   # TODO EN MAYÚSCULAS → "Composing and decomposing numbers"
        titulo = titulo.capitalize()
    archivo = "/".join(urllib.parse.quote(x, safe=SEGURO) for x in p)
    lugar = f"{materia} · {curso}"
    if len(p) == 5:   # carpeta de capítulo o unidad, como la muestra la página ("Capítulo" → "Chapter")
        lugar += " · " + re.sub(r"^cap[ií]tulo\b", "Chapter", p[3].strip(), flags=re.I)
    guias.append({"titulo": titulo, "grupo": f"{materia} · {curso}", "lugar": lugar, "archivo": archivo})

if not guias:
    print("No hay guías nuevas en este cambio."); sys.exit(0)

grupos = list(dict.fromkeys(g["grupo"] for g in guias))
if len(guias) == 1:
    encabezado, texto = f"📚 {guias[0]['titulo']}", f"Nueva guía en {guias[0]['lugar']}. Toca para abrirla."
    enlace = f"{sitio}?g={urllib.parse.quote(guias[0]['archivo'], safe=SEGURO)}"
elif len(grupos) == 1:
    lugares = list(dict.fromkeys(g["lugar"] for g in guias))
    encabezado = f"📚 {len(guias)} guías nuevas en {grupos[0]}"
    texto = " · ".join(g["titulo"] for g in guias) if len(lugares) == 1 and lugares[0] == grupos[0] \
        else " · ".join(f"{g['titulo']} ({g['lugar'].split(' · ')[-1]})" if g["lugar"] != grupos[0] else g["titulo"] for g in guias)
    enlace = sitio
else:
    encabezado, texto = f"📚 {len(guias)} guías nuevas", " · ".join(f"{g['titulo']} ({g['lugar']})" for g in guias)
    enlace = sitio
if len(encabezado) > 70:
    encabezado = encabezado[:67].rstrip() + "…"
if len(texto) > 140:
    texto = texto[:137].rstrip(" ,·") + "…"
print(encabezado, "|", texto, "|", enlace)

# Espera a que la página publique la guía (para que al tocar el aviso ya se pueda abrir)
for _ in range(20):
    try:
        with urllib.request.urlopen(urllib.request.Request(sitio + guias[0]["archivo"], method="HEAD"), timeout=20) as r:
            if r.status == 200:
                break
    except Exception:
        pass
    time.sleep(15)

def pedir(metodo, url, cuerpo=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(url, data=datos, method=metodo,
                                 headers={"Authorization": f"Key {clave}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

aviso = {"app_id": app_id, "target_channel": "push",
         "headings": {"en": encabezado, "es": encabezado}, "contents": {"en": texto, "es": texto},
         "url": enlace, "chrome_web_icon": sitio + "iconos/icon-192.png"}

def suscritos():
    """Todos los teléfonos y computadores suscritos (de a 300 por página)."""
    ids, desde = [], 0
    while True:
        e, r = pedir("GET", f"https://onesignal.com/api/v1/players?app_id={app_id}&limit=300&offset={desde}")
        if e >= 400:
            print("No pude leer la lista de suscritos:", e, r[:200])
            return ids
        lote = json.loads(r).get("players", [])
        ids += [p["id"] for p in lote if p.get("id") and not p.get("invalid_identifier")
                and (p.get("notification_types") is None or p.get("notification_types") > 0)]
        if len(lote) < 300:
            return ids
        desde += 300

# 1) A todos por grupo. 2) Si OneSignal dice que el grupo no tiene a nadie, directo a cada suscrito.
estado, resp = pedir("POST", "https://api.onesignal.com/notifications?c=push", dict(aviso, included_segments=["Total Subscriptions"]))
if estado in (401, 403):
    print("OneSignal rechazó la clave:", estado, resp); sys.exit(1)
if estado >= 400 or "errors" in resp:
    ids = suscritos()
    print(f"El grupo no funcionó ({resp[:120]}); mando directo a {len(ids)} suscrito(s).")
    if ids:
        for i in range(0, len(ids), 2000):
            estado, resp = pedir("POST", "https://api.onesignal.com/notifications?c=push", dict(aviso, include_subscription_ids=ids[i:i+2000]))
            resp = re.sub(r'"id":\s*"[^"]*"', '"id":"(ok)"', resp)
            print("Envío directo:", estado, resp)
    else:
        print("No hay nadie suscrito todavía: no se manda nada.")
        sys.exit(0)
print(estado, resp)
try:
    errores = json.loads(resp).get("errors")
except Exception:
    errores = None
if estado >= 400 or errores:
    print("OneSignal no mandó el aviso:", errores or resp)
    sys.exit(1)
