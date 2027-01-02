# Asymptora: data

[Versão em português](README.md)

Open time series on the Brazilian power sector, with the origin, the quality and the revisions of every value on
record. They come from the system operator (ONS) and the trading chamber (CCEE), twice a day, and from the regulator
(ANEEL), once a week. The code that collects them and computes the indicators on
[www.asymptora.com](https://www.asymptora.com/en/) is also here.

By [Higor Cazuza](https://orcid.org/0009-0003-0728-8764) and
[Janaína Cazuza](https://orcid.org/0009-0003-3695-8237). This page covers what you need to use the data. The full
documentation is in Portuguese, and so are the folder and column names, which are translated below.

## Why this repository exists

The data are public, but three problems get in the way of research:

1. **The source changes the past.** On 23 December 2026, ONS republished the history of wind and solar curtailment.
   The 2026 total up to 24 December went from 38.8 to 32.6 TWh, in the same field.
2. **The data may arrive incomplete.** A day without nuclear generation looks like a day with little generation.
3. **Published figures rarely come with the calculation.** Without the formula, the period and the data version,
   nobody else can recompute or dispute them.

So we record where each file came from, flag what arrived with a defect, log every later change and publish the
calculation with the data. A source value is never corrected: it is published as received, with the flag.

## Use it in five minutes

To download a single series (about 6 MB) instead of the whole repository:

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/asymptora/dados
cd dados
git sparse-checkout set series/ons/cortes-horario
```

Wind and solar curtailment by reason, in GWh per month:

```python
from pathlib import Path

import pandas as pd

folder = Path("series/ons/cortes-horario/2026")
curtailment = pd.concat(pd.read_csv(month, comment="#") for month in sorted(folder.glob("*.csv")))
curtailment["month"] = curtailment.instante.str[:7]
gwh = curtailment.pivot_table(
    index="month", columns="razao", values="energia_nao_gerada_final_mwh", aggfunc="sum"
) / 1000
print(gwh.loc["2026-09":"2026-11"].round(1))
```

```text
razao      CNF     ENE    REL
month
2026-09  875.7  2772.8  133.9
2026-10  466.0  2845.3  451.5
2026-11   52.9  2418.6  341.0
```

Output of the data as of 1 January 2027. `ENE` is surplus energy; `CNF` and `REL` are grid limits. Later revisions by
ONS can change it.

## The series

| Folder | Series | Source | From |
|---|---|---|---|
| [`series/ccee/pld-horario/`](series/ccee/pld-horario/) | Hourly spot price (PLD, settlement price of differences) by submarket | CCEE | Jan 2021 |
| [`series/ons/cmo-horario/`](series/ons/cmo-horario/) | Hourly marginal operating cost (CMO) by subsystem | ONS | Jan 2020 |
| [`series/ons/carga-horaria/`](series/ons/carga-horaria/) | Hourly load by subsystem | ONS | Jan 2020 |
| [`series/ons/geracao-horaria/`](series/ons/geracao-horaria/) | Hourly generation by subsystem and source | ONS | Apr 2023 |
| [`series/ons/carga-liquida-horaria/`](series/ons/carga-liquida-horaria/) | Hourly net load and ramp, by subsystem and for the whole system | computed by us from ONS data | Apr 2023 |
| [`series/ons/cortes-horario/`](series/ons/cortes-horario/) | Wind and solar curtailment by subsystem, hour and reason | ONS | Oct 2021 |
| [`series/ons/cortes-usina-diario/`](series/ons/cortes-usina-diario/) | Wind and solar curtailment by plant and day | ONS | Oct 2021 |
| [`series/ons/geracao-apurada-horaria/`](series/ons/geracao-apurada-horaria/) | Verified generation of the wind and solar plants covered by the curtailment data | ONS | Oct 2021 |
| [`series/ons/ear-diario/`](series/ons/ear-diario/) | Daily stored energy in hydro reservoirs (EAR) by subsystem | ONS | Jan 2000 |
| [`series/ons/ena-diario/`](series/ons/ena-diario/) | Daily natural energy inflow (ENA) by subsystem | ONS | Jan 2000 |
| [`series/ons/intercambio-horario/`](series/ons/intercambio-horario/) | Hourly energy exchange between subsystems | ONS | Jan 2023 |
| [`series/aneel/continuidade-uf/`](series/aneel/continuidade-uf/) | Duration and frequency of supply interruptions (DEC and FEC) by state, with the regulatory limits | ANEEL | 2020 |
| [`series/aneel/gd-uf-fonte/`](series/aneel/gd-uf-fonte/) | Distributed generation by state and source | ANEEL | 2026 |

ONS and CCEE series have one CSV per month, `YYYY/YYYY-MM.csv`; ANEEL series have one per year. Lines starting with
`#` carry the license, the attribution and the method. The ONS series are also available in Parquet, one file per
year, in the [`series-parquet`](https://github.com/asymptora/dados/releases/tag/series-parquet) release. Solar
curtailment starts in April 2024.

For software, [`metadados/oemetadata.json`](metadados/oemetadata.json) describes the series in the Open Energy
Metadata standard.

## Reading the columns

Times are Brasília time (UTC-03:00), and each timestamp marks the start of the interval. `MWmed` is average MW: 1 MWmed
over one hour is 1 MWh.

| Column | Meaning |
|---|---|
| `instante`, `data`, `periodo` | Start of the interval, day, period |
| `subsistema`, `submercado` | `SE` Southeast/Central-West, `S` South, `NE` Northeast, `N` North; `SIN` is the sum of the four |
| `uf`, `usina` | State, plant |
| `fonte` | `eolica` wind, `solar` centralized solar, `hidraulica` hydro, `termica` thermal, `nuclear`, `mmgd` distributed generation, estimated by ONS |
| `pld_rs_mwh`, `cmo_rs_mwh` | PLD and CMO, in BRL/MWh |
| `carga_mwmed`, `carga_liquida_mwmed`, `geracao_mwmed` | Load, net load, generation |
| `rampa_mw_h` | Change in net load from the previous hour, in MW/h |
| `razao` | Curtailment reason: `ENE` energy (available generation exceeds demand), `CNF` electrical reliability, `REL` external unavailability, `PAR` grid access opinion |
| `energia_nao_gerada_mwh` | Curtailed energy |
| `energia_nao_gerada_final_mwh` | Curtailed energy, final calculation by ONS |
| `energia_nao_gerada_regra_atual_mwh` | Final calculation with the current ONS rule applied to the whole period; computed by us up to 31 July 2025 and in September 2026 |
| `ear_mwmes`, `ear_percentual` | Stored energy, in MW-month and as % of the maximum |
| `ena_bruta_mwmed`, `ena_bruta_percentual_mlt` | Natural energy inflow, in average MW and as % of the long-term average |
| `verificado_mwmed`, `programado_mwmed` | Verified and scheduled exchange |
| `dec_horas`, `fec_interrupcoes` | Hours and number of interruptions per consumer |
| `qualidade` | `completo` complete, `parcial` part of the data is missing, `suspeito` implausible value |

The [bilingual glossary](referencias/glossario/) has the other terms, with definitions in Portuguese and the source of
each translation.

## Before you compare

- **Curtailment is an ONS estimate**, and not a measurement.
- **The ONS rule changed on 1 August 2025.** To compare dates on both sides of it, use
  `energia_nao_gerada_regra_atual_mwh`.
- **Recent values still change.** ONS often raises the curtailment of a day after the first release.
  [`revisoes/`](revisoes/) keeps each value we have seen and when we saw it.
- **First releases are only known from 19 December 2026 onwards.** Before that, the series hold what the source showed
  when we downloaded the history.
- **The exchange series changed its sign convention in 2026.** Read its [data sheet](series/ons/intercambio-horario/)
  first.
- There are no data on consumers, contracts or individual distribution companies.

## Checking our numbers

[asymptora/metodos](https://github.com/asymptora/metodos) recomputes the figures on our website in separate code. This
is an internal check between the two authors, and not peer review.

## Cite

> CAZUZA, Higor; CAZUZA, Janaína. *Asymptora: dados. Séries públicas do setor elétrico brasileiro*. Zenodo.
> https://doi.org/10.5281/zenodo.25853507

This DOI always leads to the latest version, and each version has its own. Cite the version you used and the original
source of each series. Between versions, give the commit.

## Licenses

The code is under the MIT license. Our own series and records are under CC BY 4.0. ONS and CCEE series keep the
Creative Commons Attribution license of the source. Series derived from ANEEL data are under the Open Database License
(ODbL) 1.0. Each file states its license in the header.

## Questions and errors

Questions in English are welcome in the [issues](https://github.com/asymptora/dados/issues) or at
contact@asymptora.com. If you found an error, tell us the series, the date and the value you expected.
