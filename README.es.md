# Termómetro de comebacks

[English](README.md) · **Español**

¿Qué tan fuerte es cada nuevo lanzamiento de TWICE, NMIXX o tripleS al día 1, 7 y 28, comparado con los lanzamientos anteriores del mismo artista en el mismo mercado? Los artistas incluyen sus unidades y solistas. YouTube solo muestra totales históricos, que siempre favorecen a los éxitos viejos, así que este proyecto toma una foto diaria de los contadores y compara los lanzamientos a la misma edad.

**Sitio:** [dataengileb.github.io/kpop-comeback-thermometer-v2](https://dataengileb.github.io/kpop-comeback-thermometer-v2/?lang=es) · **Alcance:** [RFP](docs/rfp.md) y [SOW](docs/sow.md) · **Evals:** [evals.md](docs/evals.md) · **Artistas y canales:** [`artists.json`](src/config/artists.json)

## Léelo en este orden

El proyecto se construyó en este orden: primero lo que pide el cliente, luego cómo se mide que está terminado, después el diseño y al final el código.

| # | Lee | Qué deja resuelto |
| --- | --- | --- |
| 1 | [RFP](docs/rfp.md) | El cliente, la pregunta, la decisión que apoya y siete criterios de aceptación |
| 2 | [SOW](docs/sow.md) | Enfoque, entregables, hitos, riesgos (incluidos los términos de YouTube) y control de cambios |
| 3 | [Suite de evals](docs/evals.md) y [`evals/`](evals) | Cada criterio de aceptación como un eval medible, con su umbral, modos de falla y datos golden, escrito antes de cualquier código |
| 4 | [ADRs](docs/adr) | Cinco decisiones de diseño y las alternativas descartadas; el [ADR 5](docs/adr/0005-evals-are-the-acceptance-gate.md) hace de los evals la compuerta de despliegue |
| 5 | [`infra/template.yaml`](infra/template.yaml) | Todos los recursos de AWS, en una sola plantilla de CloudFormation |
| 6 | [`src/`](src) y [`tests/`](tests) | Ingesta, contratos, quality gate y export; un archivo de pruebas por eval (`test_e1_…` a `test_e6_…`) |
| 7 | [`site/`](site) y [`scripts/`](scripts) | El sitio estático y los comandos para desplegar, evaluar, actualizar y publicar |

## Cómo funciona

1. Todos los días a las 07:00, hora de la Ciudad de México, Step Functions corre tres Lambdas que guardan en S3 una foto de YouTube, Last.fm y MusicBrainz. Las respuestas crudas quedan intactas en bronze. Los registros que cumplen su [contrato](src/contracts) van a silver y el resto a cuarentena, y si más del 5% lo rompe, la corrida se detiene.
2. Athena reconstruye dos tablas Iceberg gold con `MERGE` y corre revisiones de datos ([ADR 4](docs/adr/0004-gold-iceberg-tables-rebuilt-with-merge.md)).
3. Una Lambda exporta gold a un JSON fechado, que el sitio estático lee. El sitio nunca llama a AWS.
4. Antes de cualquier despliegue, `deploy.sh` corre la suite de evals: E1 y E4–E6 en local, y luego E2–E4 en una base de Athena aparte con el SQL de producción. Si un eval falla, no se despliega nada.

![Arquitectura: EventBridge Scheduler inicia Step Functions cada día, que corre tres Lambdas de ingesta hacia S3, un MERGE de Athena en tablas Iceberg gold y export_site, que escribe el JSON que sirve GitHub Pages. Aparte de la corrida diaria, scripts/deploy.sh corre la suite de evals contra su propia base de evals en Glue y despliega el stack de CloudFormation solo si pasan todas.](docs/architecture.png)

Dibujado con [Diagramon](https://github.com/dataengileb/diagramon) a partir de [esta fuente](docs/architecture.diagramon.txt). Las líneas grises punteadas son la compuerta de evals, que corre antes de cada despliegue y nunca durante la corrida diaria.

## Lo que sí es y lo que no

- Mide atención en YouTube y Last.fm, no ventas, posiciones en charts ni streams en otras plataformas.
- Los valores al día N solo existen para videos publicados después de la primera foto (25 nov 2026). Los comebacks anteriores se muestran, pero no se comparan.
- Cada lanzamiento se compara solo con los del mismo artista para el mismo mercado (Corea o Japón).
- Los usuarios de Last.fm son sobre todo occidentales, y Last.fm se omite para las unidades de tripleS porque acredita sus reproducciones a tripleS. Desde el 1 dic 2026 la API de Last.fm requiere una cuenta de pago, así que sus cifras se quedan en el 30 nov 2026 ([CR-3](docs/sow.md#8-change-control)).
- Guarda estadísticas de YouTube más allá de los 30 días que permiten sus políticas, y las compara entre sí, algo que esas políticas también prohíben. Ser un proyecto académico no lo exime: el dueño acepta el riesgo, que lo más probable es perder el acceso a la API. Un cliente comercial no podría ([riesgo](docs/sow.md#6-risks)).

## Cómo correrlo

Necesitas una cuenta de AWS, la AWS CLI y Python 3.14, con `pip install -r requirements-dev.txt`. Usa `us-east-1` salvo que definas `AWS_REGION`. Cuesta alrededor de USD 0.01 al mes por la corrida diaria, más unos USD 0.0005 por corrida de evals, todo cubierto por los créditos del free tier.

```bash
read -rs KEY && aws ssm put-parameter --region us-east-1 --type SecureString --name /comeback-thermometer/youtube-api-key --value "$KEY"
read -rs KEY && aws ssm put-parameter --region us-east-1 --type SecureString --name /comeback-thermometer/lastfm-api-key --value "$KEY"
unset KEY
ALERT_EMAIL=tu@correo.com ./scripts/deploy.sh
```

Confirma el correo de SNS. Después:

- **Correr la suite sin desplegar:** `./scripts/evals.sh`.
- **Cada lunes, y a diario durante la primera semana de un lanzamiento:** corre `./scripts/fetch_export.sh`, haz commit de `site/data/` y corre `./scripts/publish_site.sh`.
- **Cada lunes:** `./scripts/eval_titles.sh` lista los uploads nuevos que necesitan un veredicto humano.
- **Días pasados:** silver se puede reconstruir desde bronze con [`scripts/replay_bronze.py`](scripts/replay_bronze.py).
