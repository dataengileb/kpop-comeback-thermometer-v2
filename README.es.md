# Termómetro de comebacks v2

[English](README.md) · **Español**

¿Qué tan fuerte es cada nuevo lanzamiento de TWICE, NMIXX o tripleS al día 1, 7 y 28, comparado con los lanzamientos anteriores del mismo artista en el mismo mercado? Los artistas incluyen sus unidades y solistas. YouTube solo muestra totales históricos, que siempre favorecen a los éxitos viejos, así que este proyecto toma una foto diaria de los contadores.

**La v2 se construyó con evals primero.** Tiene el mismo cliente, la misma pregunta y el mismo pipeline en AWS que la [v1](https://github.com/dataengileb/kpop-comeback-thermometer), pero la [suite de evals](docs/evals.md) se escribió antes que cualquier código. Cada criterio de aceptación del [RFP](docs/rfp.md) es un eval con umbral, y nada se despliega mientras uno falle ([ADR 5](docs/adr/0005-evals-are-the-acceptance-gate.md)). Los pull requests muestran el orden, y [v1 vs. v2](docs/v1-vs-v2.md) compara los dos enfoques.

**Sitio:** [dataengileb.github.io/kpop-comeback-thermometer-v2](https://dataengileb.github.io/kpop-comeback-thermometer-v2/?lang=es) · **Alcance:** [RFP](docs/rfp.md) y [SOW](docs/sow.md) · **Evals:** [evals.md](docs/evals.md) · **Artistas y canales:** [`artists.json`](src/config/artists.json)

## Cómo funciona

1. Todos los días a las 07:00, hora de la Ciudad de México, Step Functions corre tres Lambdas que guardan en S3 una foto de YouTube, Last.fm y MusicBrainz. Las respuestas crudas quedan intactas en bronze. Los registros que cumplen su [contrato](src/contracts) van a silver y el resto a cuarentena, y si más del 5% lo rompe, la corrida se detiene.
2. Athena reconstruye dos tablas Iceberg gold con `MERGE` y corre revisiones de datos ([ADR 4](docs/adr/0004-gold-iceberg-tables-rebuilt-with-merge.md)).
3. Una Lambda exporta gold a un JSON fechado, que el sitio estático lee. El sitio nunca llama a AWS.
4. **Antes de cualquier despliegue**, `deploy.sh` corre la suite de evals: E1 y E4–E6 en local, y luego E2–E4 en una base de Athena aparte con el SQL de producción.

![Arquitectura: EventBridge Scheduler inicia Step Functions cada día, que corre tres Lambdas de ingesta hacia S3, un MERGE de Athena en tablas Iceberg gold y export_site, que escribe el JSON que sirve GitHub Pages. Aparte de la corrida diaria, scripts/deploy.sh corre la suite de evals contra su propia base de evals en Glue y despliega el stack de CloudFormation solo si pasan todas.](docs/architecture.png)

Dibujado con [Diagramon](https://github.com/dataengileb/diagramon) a partir de [esta fuente](docs/architecture.diagramon.txt). Las líneas grises punteadas son la compuerta de evals: `deploy.sh` corre antes de cada despliegue, nunca en la corrida diaria, y los evals de gold usan una base `_eval` aparte sobre `evals/`.

## Lo que sí es y lo que no

- Mide atención en YouTube y Last.fm, no ventas, posiciones en charts ni streams en otras plataformas.
- Los valores al día N solo existen para videos publicados después de la primera foto (25 nov 2026, heredada de la v1). Los comebacks anteriores se muestran, pero no se comparan.
- Cada lanzamiento se compara solo con los del mismo artista para el mismo mercado (Corea o Japón).
- Los usuarios de Last.fm son sobre todo occidentales, y Last.fm se omite para las unidades de tripleS porque acredita sus reproducciones a tripleS.
- Guarda estadísticas de YouTube más allá de los 30 días que permiten sus políticas, y las compara entre sí. Se acepta en este proyecto académico sin fines comerciales, no para un cliente comercial ([riesgo](docs/sow.md#6-risks)).

## Cómo correrlo

Necesitas una cuenta de AWS, la AWS CLI y Python 3.14, con `pip install -r requirements-dev.txt`. Usa `us-east-1` salvo que definas `AWS_REGION`. Cuesta alrededor de USD 0.01 al mes por la corrida diaria, más unos USD 0.0005 por corrida de evals, todo cubierto por los créditos del free tier.

```bash
read -rs KEY && aws ssm put-parameter --region us-east-1 --type SecureString --name /comeback-thermometer/youtube-api-key --value "$KEY"
read -rs KEY && aws ssm put-parameter --region us-east-1 --type SecureString --name /comeback-thermometer/lastfm-api-key --value "$KEY"
unset KEY
ALERT_EMAIL=tu@correo.com ./scripts/deploy.sh
```

Confirma el correo de SNS. Para correr la suite sin desplegar: `./scripts/evals.sh`. Para actualizar el sitio, corre `./scripts/fetch_export.sh`, haz commit de `site/data/` y luego `./scripts/publish_site.sh`, cada lunes y a diario durante la primera semana de un lanzamiento. Cada lunes, `./scripts/eval_titles.sh` también lista los uploads nuevos por revisar. La v2 arrancó con una copia de la historia cruda de la v1, reconstruida con [`scripts/replay_bronze.py`](scripts/replay_bronze.py).
