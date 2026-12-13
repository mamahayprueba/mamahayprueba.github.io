"""Revisa en OneSignal quién está suscrito a los avisos (sin mostrar claves ni identificadores)
y, si se pide, manda un aviso de prueba a todos."""
import json, os, re, sys, time, urllib.error, urllib.request

app_id = os.environ.get("ONESIGNAL_APP_ID", "").strip()
_clave = os.environ.get("ONESIGNAL_API_KEY", "")
claves = re.findall(r"os_v2_[A-Za-z0-9_]+", _clave) or ["".join(_clave.split())]
clave = claves[0]
SITIO = os.environ.get("SITIO", "https://mamahayprueba.github.io/")

def pedir(metodo, url, cuerpo=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(url, data=datos, method=metodo,
                                 headers={"Authorization": f"Key {clave}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

TIPOS = {5: "Chrome/Android", 17: "Safari Mac", 8: "Firefox", 0: "iPhone app", 1: "Android app", 11: "email", 14: "SMS"}
estado, resp = pedir("GET", f"https://onesignal.com/api/v1/players?app_id={app_id}&limit=50")
print("Lista de suscripciones:", estado)
try:
    d = json.loads(resp)
    jugadores = d.get("players", [])
    ids = [p["id"] for p in jugadores if p.get("id")]
    print("Total registradas:", d.get("total_count", len(jugadores)))
    for p in jugadores:
        nt = p.get("notification_types")
        print(f"- {TIPOS.get(p.get('device_type'), p.get('device_type'))}: "
              f"estado {'SUSCRITO' if (nt is None or nt > 0) and not p.get('invalid_identifier') else 'NO suscrito'} "
              f"(notification_types={nt}, token={'sí' if p.get('identifier') else 'no'}, invalido={p.get('invalid_identifier')}), "
              f"última vez {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(p.get('last_active') or 0))}, "
              f"creada {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(p.get('created_at') or 0))}, sdk {p.get('sdk')}")
    if not jugadores:
        print("Respuesta:", resp[:300])
except Exception:
    ids = []
    print("Respuesta:", resp[:300])

if os.environ.get("ENVIAR_PRUEBA", "").lower() == "true":
    t = "Esto es una prueba de los avisos de ¡Mamá, hay prueba!"
    cuerpo = {"app_id": app_id, "target_channel": "push", "included_segments": ["Total Subscriptions"],
              "headings": {"en": "🔔 Aviso de prueba", "es": "🔔 Aviso de prueba"}, "contents": {"en": t, "es": t},
              "url": SITIO, "chrome_web_icon": SITIO + "iconos/icon-192.png"}
    limpio = lambda r: re.sub(r'"id":\s*"[^"]*"', '"id":"(ok)"', r)
    for seg in ("Total Subscriptions", "Subscribed Users", "Active Subscriptions"):
        estado, resp = pedir("POST", "https://api.onesignal.com/notifications?c=push", dict(cuerpo, included_segments=[seg]))
        print(f"Aviso de prueba al grupo '{seg}':", estado, limpio(resp))
        if estado < 400 and '"errors"' not in resp:
            break
    else:
        if ids:
            c2 = {k: v for k, v in cuerpo.items() if k != "included_segments"}
            estado, resp = pedir("POST", "https://api.onesignal.com/notifications?c=push", dict(c2, include_subscription_ids=ids))
            print(f"Aviso de prueba directo a las {len(ids)} suscripciones:", estado, limpio(resp))
