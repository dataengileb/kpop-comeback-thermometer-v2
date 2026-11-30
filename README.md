# Comeback Thermometer v2

How strong is each new TWICE, NMIXX or tripleS launch at day 1, 7 and 28, compared with the same artist's earlier launches in the same market?

The same client, question and AWS pipeline as [v1](https://github.com/dataengileb/kpop-comeback-thermometer), built in a different order. The [eval suite](docs/evals.md) was written first: every acceptance criterion in the [RFP](docs/rfp.md) is a measurable eval, and nothing deploys while one fails ([ADR 5](docs/adr/0005-evals-are-the-acceptance-gate.md)). The pull requests show the order: scope and evals, then golden datasets with every eval failing, then the code that turns them green.

**Status:** eval suite and golden datasets in place; every eval fails because nothing is built yet. See the [SOW](docs/sow.md) for milestones.
