#!/usr/bin/env python3
"""Publica métricas, logs y el dashboard de MiniBiblioteca en CloudWatch.

Se ejecuta desde el pipeline, después del despliegue. Los datos son una
fotografía tomada en cada ejecución (no es recolección continua).
"""
import datetime as dt
import json
import os
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

REGION = os.getenv("AWS_REGION", "us-east-1")
NS = os.getenv("NAMESPACE", "minibiblioteca")
SHA = os.getenv("GITHUB_SHA", "local")[:7]
RUN = f'{os.getenv("GITHUB_RUN_ID", "0")}-{os.getenv("GITHUB_RUN_ATTEMPT", "1")}'
JACOCO = os.getenv("JACOCO_XML", "jacoco/jacoco.xml")
ESPACIO = "MiniBiblioteca"
GRUPO = "/minibiblioteca/eks"
SERVICIOS = ["backend", "frontend"]
PROM = "http://127.0.0.1:9090"


def run(*cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def metrica(nombre, valor, unidad="None", servicio=None):
    cmd = ["aws", "cloudwatch", "put-metric-data", "--region", REGION,
           "--namespace", ESPACIO, "--metric-name", nombre,
           "--value", str(round(valor, 2)), "--unit", unidad]
    if servicio:
        cmd += ["--dimensions", f"Servicio={servicio}"]
    run(*cmd)
    print(f"  {nombre} [{servicio or 'pipeline'}] = {round(valor, 2)}")


# ---------- 1. Tráfico de verificación ----------
def generar_trafico():
    host = run("kubectl", "get", "svc", "frontend", "-n", NS, "-o",
               "jsonpath={.status.loadBalancer.ingress[0].hostname}").strip()
    # Dos tandas separadas para que Prometheus alcance a tomar varias muestras
    for tanda in (1, 2):
        for i in range(1, 41):
            rutas = ["/api/libros", "/api/resumen"]
            if i % 5 == 0:
                rutas.append("/api/libros/999")  # error 404 intencional
            for ruta in rutas:
                try:
                    urllib.request.urlopen(f"http://{host}{ruta}", timeout=5).read()
                except OSError:
                    pass
        print(f"  Tanda {tanda} de tráfico enviada")
        time.sleep(35)


# ---------- 2. Métricas desde Prometheus ----------
def consultar(promql):
    url = f"{PROM}/api/v1/query?" + urllib.parse.urlencode({"query": promql})
    with urllib.request.urlopen(url, timeout=15) as r:
        resultado = json.load(r)["data"]["result"]
    return float(resultado[0]["value"][1]) if resultado else None


def publicar_prometheus():
    tunel = subprocess.Popen(
        ["kubectl", "port-forward", "-n", "istio-system", "svc/prometheus", "9090:9090"],
        stdout=subprocess.DEVNULL)
    try:
        for _ in range(30):
            try:
                urllib.request.urlopen(f"{PROM}/-/ready", timeout=2)
                break
            except OSError:
                time.sleep(2)
        for s in SERVICIOS:
            pods = f'namespace="{NS}",pod=~"{s}-.*",container!="",container!="POD"'
            req = (f'istio_requests_total{{reporter="destination",'
                   f'destination_workload_namespace="{NS}",destination_workload="{s}"')
            consultas = [
                ("CPU", f"sum(rate(container_cpu_usage_seconds_total{{{pods}}}[2m]))*1000", "None", False),
                ("MemoriaMB", f"sum(container_memory_working_set_bytes{{{pods}}})/1048576", "Megabytes", False),
                ("Solicitudes", f"sum(increase({req}}}[5m]))", "Count", True),
                ("Errores4xx", f'sum(increase({req},response_code=~"4.."}}[5m]))', "Count", True),
                ("Errores5xx", f'sum(increase({req},response_code=~"5.."}}[5m]))', "Count", True),
            ]
            for nombre, q, unidad, cero_si_vacio in consultas:
                valor = consultar(q)
                if valor is None:
                    if not cero_si_vacio:
                        print(f"::warning::Sin datos para {nombre} de {s}")
                        continue
                    valor = 0.0
                metrica(nombre, valor, unidad, s)
    finally:
        tunel.terminate()


def publicar_disponibilidad():
    for s in SERVICIOS:
        d = json.loads(run("kubectl", "get", "deployment", s, "-n", NS, "-o", "json"))
        listas = d["status"].get("availableReplicas", 0)
        metrica("Disponibilidad", 100 * listas / d["spec"]["replicas"], "Percent", s)


# ---------- 3. Cobertura de pruebas (JaCoCo) ----------
def publicar_cobertura():
    for c in ET.parse(JACOCO).getroot().findall("counter"):
        if c.get("type") == "LINE":
            cubiertas, no = int(c.get("covered")), int(c.get("missed"))
            metrica("CoberturaPruebas", 100 * cubiertas / (cubiertas + no), "Percent")
            return
    raise RuntimeError("El reporte JaCoCo no contiene cobertura de líneas")


# ---------- 4. Logs ----------
def aws_logs(*args, tolerar=False):
    r = subprocess.run(["aws", "logs", *args, "--region", REGION],
                       capture_output=True, text=True)
    if r.returncode and not (tolerar and "ResourceAlreadyExists" in r.stderr):
        raise RuntimeError(r.stderr.strip())


def publicar_logs():
    aws_logs("create-log-group", "--log-group-name", GRUPO, tolerar=True)
    aws_logs("put-retention-policy", "--log-group-name", GRUPO, "--retention-in-days", "7")
    for s in SERVICIOS:
        salida = run("kubectl", "logs", "-n", NS, "-l", f"app={s}", "--all-containers",
                     "--prefix", "--timestamps", "--since=10m", "--tail=300",
                     "--max-log-requests=10")
        eventos = []
        for linea in salida.splitlines():
            try:
                prefijo, marca, texto = linea.split(" ", 2)
                momento = dt.datetime.strptime(marca[:19], "%Y-%m-%dT%H:%M:%S")
            except ValueError:
                continue
            ms = int(momento.replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
            eventos.append({"timestamp": ms, "message": f"{prefijo} {texto}"[:8000]})
        if not eventos:
            print(f"::warning::Sin logs recientes de {s}")
            continue
        eventos.sort(key=lambda e: e["timestamp"])
        flujo = f"{s}/{SHA}-{RUN}"
        aws_logs("create-log-stream", "--log-group-name", GRUPO,
                 "--log-stream-name", flujo, tolerar=True)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"logGroupName": GRUPO, "logStreamName": flujo, "logEvents": eventos}, f)
        aws_logs("put-log-events", "--cli-input-json", f"file://{f.name}")
        print(f"  {len(eventos)} eventos de {s} enviados a {GRUPO}")


# ---------- 5. Dashboard como código ----------
def widget(titulo, x, y, ancho, metricas, vista="timeSeries", stat="Maximum"):
    return {"type": "metric", "x": x, "y": y, "width": ancho, "height": 6,
            "properties": {"title": titulo, "region": REGION, "view": vista,
                           "stat": stat, "period": 60, "metrics": metricas}}


def por_servicio(nombre):
    return [[ESPACIO, nombre, "Servicio", s] for s in SERVICIOS]


def publicar_dashboard():
    errores = [[ESPACIO, n, "Servicio", s]
               for s in SERVICIOS for n in ("Errores4xx", "Errores5xx")]
    consulta = (f"SOURCE '{GRUPO}' | fields @timestamp, @message "
                r'| filter @message like /" (4\d\d|5\d\d) / '
                "| sort @timestamp desc | limit 50")
    cuerpo = {"widgets": [
        widget("Tiempo de despliegue (s)", 0, 0, 8, [[ESPACIO, "TiempoDespliegue"]], "singleValue"),
        widget("Cobertura de pruebas (%)", 8, 0, 8, [[ESPACIO, "CoberturaPruebas"]], "singleValue"),
        widget("Disponibilidad (%)", 16, 0, 8, por_servicio("Disponibilidad"), "singleValue", "Minimum"),
        widget("CPU (milicores)", 0, 6, 12, por_servicio("CPU")),
        widget("Memoria (MB)", 12, 6, 12, por_servicio("MemoriaMB")),
        widget("Solicitudes (últimos 5 min)", 0, 12, 12, por_servicio("Solicitudes")),
        widget("Errores HTTP (últimos 5 min)", 12, 12, 12, errores),
        {"type": "log", "x": 0, "y": 18, "width": 24, "height": 8,
         "properties": {"title": "Logs con errores 4xx/5xx", "region": REGION,
                        "query": consulta, "view": "table"}},
    ]}
    run("aws", "cloudwatch", "put-dashboard", "--region", REGION,
        "--dashboard-name", ESPACIO, "--dashboard-body", json.dumps(cuerpo))
    print(f"  Dashboard '{ESPACIO}' actualizado")


if __name__ == "__main__":
    for titulo, paso in [("Tráfico", generar_trafico), ("Cobertura", publicar_cobertura),
                         ("Disponibilidad", publicar_disponibilidad),
                         ("Prometheus", publicar_prometheus), ("Logs", publicar_logs),
                         ("Dashboard", publicar_dashboard)]:
        print(f"== {titulo}", flush=True)
        paso()
