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
    titulo = re.sub(r"_+", " ", titulo).strip()
    archivo = "/".join(urllib.parse.quote(x, safe=SEGURO) for x in p)
    guias.append({"titulo": titulo, "grupo": f"{materia} · {curso}", "archivo": archivo})

if not guias:
    print("No hay guías nuevas en este cambio."); sys.exit(0)

grupos = list(dict.fromkeys(g["grupo"] for g in guias))
if len(guias) == 1:
    encabezado, texto = f"📚 Nueva guía: {grupos[0]}", guias[0]["titulo"]
    enlace = f"{sitio}?g={urllib.parse.quote(guias[0]['archivo'], safe=SEGURO)}"
elif len(grupos) == 1:
    encabezado, texto = f"📚 {len(guias)} guías nuevas: {grupos[0]}", ", ".join(g["titulo"] for g in guias)
    enlace = sitio
else:
    encabezado, texto = f"📚 {len(guias)} guías nuevas", ", ".join(grupos)
    enlace = sitio
if len(texto) > 140:
    texto = texto[:137].rstrip(" ,") + "…"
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

def enviar(segmento):
    cuerpo = {"app_id": app_id, "target_channel": "push", "included_segments": [segmento],
              "headings": {"en": encabezado, "es": encabezado}, "contents": {"en": texto, "es": texto},
              "url": enlace, "chrome_web_icon": sitio + "iconos/icon-192.png"}
    estado, resp = 0, ""
    for esquema in ("Key", "Basic"):   # "Basic" es para claves antiguas de OneSignal
        req = urllib.request.Request("https://api.onesignal.com/notifications?c=push", data=json.dumps(cuerpo).encode(),
                                     headers={"Authorization": f"{esquema} {clave}", "Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            estado, resp = e.code, e.read().decode()
        if estado not in (401, 403):
            break
    return estado, resp

for clave in candidatas:
    estado, resp = enviar("Total Subscriptions")
    if estado >= 400 and estado not in (401, 403) or "segment" in resp.lower() and "error" in resp.lower():
        estado, resp = enviar("Subscribed Users")   # nombre antiguo del grupo "todos"
    if estado not in (401, 403):
        break
    print(f"Candidata {candidatas.index(clave)+1} ({len(clave)} caracteres) no sirvió.")
print(estado, resp)
try:
    errores = json.loads(resp).get("errors")
except Exception:
    errores = None
if estado >= 400 or errores:
    print("OneSignal no mandó el aviso:", errores or resp)
    sys.exit(1)
