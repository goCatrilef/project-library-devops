# MiniBiblioteca DevSecOps · EV3

[![CI-CD](https://github.com/goCatrilef/project-library-devops/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/goCatrilef/project-library-devops/actions/workflows/ci-cd.yml)

**Ingeniería DevOps (DOY0101)** · Evaluación Parcial N°3 · Gonzalo Catrilef F. (trabajo individual)

Backend Spring Boot y frontend Nginx. **GitHub Actions** revisa seguridad y calidad y, en `main`, despliega en **Amazon EKS** con **Istio, Prometheus, Kiali y CloudWatch**.

> Los recursos de AWS son temporales y se borran tras la evaluación; las capturas muestran su funcionamiento.

## Guía rápida para revisar

| Indicador | En una línea | Ver |
|---|---|---|
| IE1 · Monitoreo | Logs, métricas, errores y disponibilidad | [Ir](#ie1--monitoreo-y-logs) |
| IE2 · Despliegue | EKS y observabilidad instalada por el pipeline | [Ir](#ie2--despliegue-en-eks) |
| IE3 · Dashboard | CloudWatch actualizado en cada despliegue | [Ir](#ie3--dashboard) |
| IE4 · Integración | Qué aporta cada herramienta y qué decisiones permite | [Ir](#ie4--integración-y-decisiones) |
| IE5 · Cumplimiento | Snyk, JaCoCo, SonarQube y protección de ramas | [Ir](#ie5--políticas-de-cumplimiento) |
| IE6 · Bloqueos | Dos fallas provocadas detienen el pipeline | [Ir](#ie6--el-pipeline-se-detiene) |

## Cómo funciona

```mermaid
flowchart LR
    S[1. Snyk] --> P[2. Pruebas + JaCoCo] --> Q[3. SonarQube] --> D[4. Smoke test] --> E[5. Deploy EKS<br/>solo main]
    E --> A[frontend ×1 → backend ×2]
    E --> O[Prometheus · Kiali · CloudWatch]
```

> Si un job falla, los siguientes no corren.

## IE2 · Despliegue en EKS

- Clúster `eks-k8s-ev3-devops` con 2 nodos `t3.medium` (`us-east-1`).
- El job 5 publica las imágenes en ECR, instala Istio, Prometheus y Kiali, aplica [`k8s/`](k8s/) y prueba la URL pública.
- **Trazabilidad:** commit → PR → run → imagen `:<servicio>-<SHA>` → pod → logs con el SHA.

![Pipeline completo](docs/evidencias/ie2-08-pipeline-51-completo-url-y-tiempo.png)

![Pods y servicios](docs/evidencias/ie2-06-kubectl-pods-y-servicios.png)

<details>
<summary>Más evidencias: clúster, nodos, malla y aplicación</summary>

![Clúster activo](docs/evidencias/ie2-01-eks-cluster-activo.png)

![Grupo de nodos](docs/evidencias/ie2-02-eks-grupo-nodos-activo.png)

![Nodos](docs/evidencias/ie2-03-kubectl-nodos-y-sistema.png)

![Istio, Prometheus y Kiali](docs/evidencias/ie2-04-istio-prometheus-kiali-running.png)

![Job 5](docs/evidencias/ie2-05-pipeline-job5-despliegue-exitoso.png)

![Aplicación publicada](docs/evidencias/ie2-07-aplicacion-publicada-en-eks.png)

</details>

## IE1 · Monitoreo y logs

| Qué se observa | Dónde |
|---|---|
| Disponibilidad, CPU, memoria, solicitudes y errores 4xx/5xx | CloudWatch |
| Tráfico entre servicios, mTLS y errores | Kiali |
| Logs de todos los contenedores (7 días) | CloudWatch Logs `/minibiblioteca/eks` |

El pipeline genera tráfico de prueba, con **errores 404 a propósito**.

![Grafo de Kiali](docs/evidencias/ie1-02-kiali-grafo-trafico-errores.png)

![Logs en CloudWatch](docs/evidencias/ie1-06-cloudwatch-logs-centralizados.png)

<details>
<summary>Más evidencias de Kiali</summary>

![Namespace](docs/evidencias/ie1-01-kiali-namespace-saludable.png)

![mTLS y errores](docs/evidencias/ie1-03-kiali-conexion-mtls-errores-4xx.png)

![Métricas del backend](docs/evidencias/ie1-04-kiali-metricas-entrantes-backend.png)

![Logs 200 y 404](docs/evidencias/ie1-05-kiali-logs-200-y-404.png)

</details>

## IE3 · Dashboard

[`scripts/observabilidad.py`](scripts/observabilidad.py) crea el dashboard `MiniBiblioteca` con tiempo de despliegue, cobertura, disponibilidad, CPU, memoria, solicitudes, errores y logs.

![Dashboard de CloudWatch](docs/evidencias/ie3-01-dashboard-cloudwatch-completo.png)

## IE4 · Integración y decisiones

| Herramienta | Job | Qué entrega o controla |
|---|---|---|
| Snyk | 1 | Bloquea vulnerabilidades Critical |
| JUnit, Mockito y JaCoCo | 2 | Bloquea pruebas fallidas o cobertura < 80 % |
| SonarQube Cloud | 3 | Bloquea si no pasa el Quality Gate |
| Smoke tests | 4 y 5 | Comprueban que la app responda |
| Istio, Prometheus y Kiali | 5 | Tráfico, errores, recursos y topología |
| CloudWatch | 5 | Métricas, logs y dashboard |

**¿Qué harías si tras un despliegue suben los errores, la CPU o la memoria?**

Lo primero que haría sería revisar las métricas de Prometheus y CloudWatch, comparando el comportamiento de la aplicación antes y después del despliegue. Posteriormente, utilizaría Kiali para identificar si existen errores en la comunicación entre el frontend y el backend, complementando el análisis con los logs de la aplicación.

Si identifico que el nuevo despliegue está afectando la disponibilidad del servicio, realizaría un rollback a la última versión estable. Una vez recuperado el servicio, investigaría la causa raíz del problema para evitar que vuelva a ocurrir.

**¿Cómo te ayudan la cobertura, el tiempo de despliegue y los bloqueos a mejorar?**

En conjunto, estas métricas nos permiten tomar decisiones basadas en datos, reducir riesgos y aplicar una mejora continua al proceso de desarrollo y despliegue.

> Cobertura: permite identificar cuánto código está siendo ejecutado por las pruebas y mantener un estándar mínimo del 80 %.

> Tiempo de despliegue: permite identificar cuellos de botella y oportunidades de optimización dentro del pipeline.

> Bloqueos: permiten detectar vulnerabilidades, errores y problemas de calidad antes de llegar a producción.

## IE5 · Políticas de cumplimiento

- Sin vulnerabilidades **Critical** en dependencias (Snyk).
- Todas las pruebas aprobadas y **cobertura ≥ 80 %** (JaCoCo).
- **Quality Gate** de SonarQube Cloud aprobado (backend).
- `main` y `develop` solo por Pull Request, con 4 checks obligatorios y **sin bypass**.
- Workflow con permiso mínimo (`contents: read`) y credenciales en GitHub Secrets.

![Protección de ramas](docs/evidencias/ie5-01-proteccion-ramas-checks-sin-bypass.png)


## IE6 · El pipeline se detiene

| Prueba provocada | Resultado |
|---|---|
| Calidad (PR #25): una prueba espera 4 libros y recibe 2 | Falla el job 2 y se bloquea el merge |
| Seguridad (PR #26): `jackson 3.1.7` (CVE-2026-110879) | Falla el Security Gate y se bloquea el merge |

![Detenido por calidad](docs/evidencias/ie6-03-calidad-pipeline-detenido.png)

![Merge bloqueado por seguridad](docs/evidencias/ie6-06-seguridad-pr26-merge-bloqueado.png)

<details>
<summary>Más evidencias de los bloqueos</summary>

![Prueba fallida](docs/evidencias/ie6-02-calidad-log-prueba-fallida.png)

![PR #25 (antes de quitar el bypass)](docs/evidencias/ie6-01-calidad-pr25-merge-bloqueado.png)

![Detenido por seguridad](docs/evidencias/ie6-04-seguridad-pipeline-detenido.png)

![Security Gate](docs/evidencias/ie6-05-seguridad-security-gate-bloqueado.png)

</details>

## Decisiones técnicas

**¿Por qué EKS con Istio, Prometheus y Kiali en vez de EC2 con Compose?**

La decisión de utilizar EKS fue evolucionar hacia una arquitectura más escalable, resiliente y observable, evitando depender de una única instancia EC2 para ejecutar nuestros contenedores.

Docker Compose es una buena alternativa para ambientes locales o proyectos de menor complejidad. Sin embargo, Kubernetes nos permite administrar las réplicas, recuperar contenedores ante fallos, controlar los recursos y realizar actualizaciones progresivas.

La integración de Istio, Prometheus y Kiali nos permite pasar de una arquitectura donde principalmente ejecutábamos contenedores a una arquitectura donde podemos orquestar, monitorear y comprender el comportamiento de nuestra aplicación en ejecución, facilitando la detección de incidentes y la toma de decisiones basadas en métricas.

**¿Por qué enviar los datos a CloudWatch con un script y etiquetar las imágenes con el SHA?**

La decisión de utilizar un script surgió debido a las limitaciones de permisos IAM del rol asociado a los nodos de EKS, que impedían publicar métricas directamente en CloudWatch mediante la integración nativa.

Como alternativa, decidí automatizar el envío de métricas mediante un script ejecutado desde GitHub Actions, aprovechando los permisos disponibles y evitando modificar los roles de AWS.

Por otra parte, etiquetar las imágenes Docker con el SHA del commit nos permite mantener la trazabilidad entre el código fuente y la versión desplegada en producción.

**¿Por qué impedir el bypass de las reglas de las ramas?**

La decisión de impedir el bypass fue garantizar que todos los cambios que lleguen a producción cumplan con los estándares de seguridad y calidad definidos en el proyecto, independientemente de los permisos que tenga el desarrollador.

De esta manera, evitamos que se incorporen cambios con vulnerabilidades críticas, pruebas fallidas, cobertura inferior al 80 % o que no cumplan con el Quality Gate de SonarQube.


## Uso de IA

Usé **Claude (Anthropic)** como guía paso a paso, para mantener el orden de las ideas, revisar la implementación de los manifiestos de Kubernetes y el script de observabilidad, diagnosticar fallas y los diagramas. 

Apliqué los cambios con Pull Requests y los verifiqué con el pipeline, `kubectl`, Kiali y AWS. Las respuestas de decisiones y la reflexión son mías.

Anthropic. (2026).

## Conclusiones y reflexión personal

**¿Qué aprendiste y cuál fue el problema más difícil?**

Uno de los mayores desafíos fue integrar las distintas herramientas dentro del pipeline CI/CD, asegurando que cada etapa cumpliera su propósito y que, ante cualquier incumplimiento, el proceso se detuviera antes de llegar a producción.

También pude comprender las ventajas de Kubernetes frente a una arquitectura tradicional y la importancia de contar con herramientas de monitoreo para identificar problemas de manera oportuna.

**¿Cuál fue tu contribución y qué mejorarías?**

Mi contribución estuvo en cada detalle y revisión para una correcta implementación y automatización del proceso, integrando herramientas de seguridad, calidad, pruebas automatizadas, contenerización y despliegue en Kubernetes.

Como mejora futura, incorporaría Infrastructure as Code mediante Terraform, permitiendo que la infraestructura sea reproducible, versionada y auditable.

---