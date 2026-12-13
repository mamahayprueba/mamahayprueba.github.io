"""Revisa en OneSignal quién está suscrito a los avisos (sin mostrar claves ni identificadores)
y, si se pide, manda un aviso de prueba a todos."""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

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
        tok = p.get("identifier") or ""
        print(f"    servidor de avisos: {urllib.parse.urlparse(tok).hostname if tok.startswith('http') else ('(sin url)' if tok else '(vacío)')}, "
              f"claves web: {bool(p.get('web_auth'))}/{bool(p.get('web_p256'))}, sistema {p.get('device_os')}, modelo {p.get('device_model')}, "
              f"sesiones {p.get('session_count')}, prueba {p.get('test_type')}")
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

# Últimos avisos enviados y qué pasó con cada uno
estado, resp = pedir("GET", f"https://onesignal.com/api/v1/notifications?app_id={app_id}&limit=8")
print("Últimos avisos:", estado)
try:
    for n in json.loads(resp).get("notifications", []):
        print(f"- {time.strftime('%H:%M UTC', time.gmtime(n.get('queued_at') or 0))} "
              f"'{(n.get('headings') or {}).get('es') or (n.get('headings') or {}).get('en')}': "
              f"enviados {n.get('successful')}, fallidos {n.get('failed')}, con error {n.get('errored')}, "
              f"abiertos {n.get('converted')}, pendientes {n.get('remaining')}, "
              f"destino {'directo' if n.get('include_player_ids') or n.get('include_subscription_ids') else n.get('included_segments')}, "
              f"por plataforma {json.dumps(n.get('platform_delivery_stats'))}")
except Exception:
    print("Respuesta:", resp[:400])

# Prueba A/B: separa si lo que no se muestra es el texto o el enlace de la guía
if os.environ.get("PRUEBA_AB", "").lower() == "true" and ids:
    guia = SITIO + "?g=guias%2F4-basico%2Fmatematicas%2FCap%25C3%25ADtulo%25201%2F2026-12-13%2520COMPOSING%2520AND%2520DECOMPOSING%2520NUMBERS.pdf"
    base = {"app_id": app_id, "target_channel": "push", "chrome_web_icon": SITIO + "iconos/icon-192.png", "include_subscription_ids": ids}
    pruebas = [("A", "🔔 Prueba A", "Texto corto con el enlace de la guía.", guia),
               ("B", "📚 Prueba B: Composing and decomposing numbers", "Nueva guía en Math · 4th Grade · Chapter 1. Toca para abrirla.", SITIO)]
    for letra, h, c, u in pruebas:
        e, r = pedir("POST", "https://api.onesignal.com/notifications?c=push", dict(base, headings={"en": h, "es": h}, contents={"en": c, "es": c}, url=u))
        print(f"Prueba {letra}:", e, re.sub(r'"id":\s*"[^"]*"', '"id":"(ok)"', r))
        time.sleep(15)
