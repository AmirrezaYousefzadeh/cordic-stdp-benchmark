# Search log: CORDIC in spiking-neural-network and neuromorphic hardware

All searches were run on **2026-12-04** with the scripts in `survey/scripts/`. Every raw answer of the databases is kept in `survey/raw/`, and the Crossref record of every DOI we rely on is in `survey/evidence/`. All numbers below are computed from these files by `scripts/make_tables.py` and `scripts/make_log.py`.

## 1. Databases and query forms

**OpenAlex** (`api.openalex.org/works`, no API key). Query form:

```
filter=title_and_abstract.search.exact:cordic,title_and_abstract.search:<topic words>,from_publication_date:2008-01-01
```

The word *cordic* must occur literally in the title or abstract. The topic words are stemmed and all of them must occur in the title or abstract (a Boolean expression where shown). All hits of every query were retrieved (page size 200), so nothing was cut off by ranking.

The plain `search=` parameter was tried first and dropped. OpenAlex stems *CORDIC* to *cord* and searches the full text there: `search=CORDIC spiking neural network` returned 30 726 works since 2008, mostly on the spinal cord, and `title_and_abstract.search:cordic` returned 321 397. The exact form returns 2 563 works since 2008 with *cordic* in the title or abstract.

**Semantic Scholar** (`api.semanticscholar.org/graph/v1`, no API key). (a) `paper/search` (relevance ranking, the 100 best-ranked records) with the query strings of the task; (b) two Boolean `paper/search/bulk` queries (year 2008-), all hits retrieved. Semantic Scholar also stems *CORDIC* to *cord*, so its totals are large and the records were filtered afterwards for the word CORDIC in the title or abstract. Without a key the service answered HTTP 429 most of the time; the script retried.

Relevance queries that could not be completed because of the rate limit: S05, S08, S15, S19, S20, S21, S22, S23, S24 (see the table).

**Crossref** (`api.crossref.org/works`, public pool). `query.bibliographic=<query>`, `filter=from-pub-date:2008-01-01`, the 100 best-ranked records. Crossref ranks by a fuzzy match, so the totals are not meaningful; the records were filtered afterwards for the word CORDIC in the title or deposited abstract.

**Citation following** (OpenAlex). For each of the 21 held application papers (the task asked for Heidarpur 2019 and Wu 2021; all 21 were done): all citing works (`filter=cites:<id>`) and all works in its reference list (`filter=cited_by:<id>`). Kept for screening: those with CORDIC in the title or abstract.

**Full-text check** (OpenAlex, `fulltext.search.exact:cordic`). Two extra queries list works whose indexed full text contains the word CORDIC while their title and abstract are about spiking hardware. They were not used for inclusion (see section 6).

## 2. Inclusion and exclusion criteria as applied

**Included:** a work whose title or abstract shows that CORDIC, or a shift-and-add unit that the authors call CORDIC, is used in the hardware of a spiking neuron model, a synapse model, a glia (astrocyte) model or a plasticity rule. Journal papers, conference papers and conference abstracts with a DOI registered at Crossref. Journal and conference versions of the same work are kept as separate entries and marked.

**Excluded:**

- CORDIC in non-spiking neural networks (activation functions, softmax, neuron multiply-accumulate units, LSTM and DNN accelerators). Up to 10 of these are listed as the adjacent field in `adjacent_works.csv`.
- CORDIC arithmetic papers without a neuron, synapse, glia or plasticity model.
- Signal-processing, instrumentation and classifier uses of CORDIC, also in neural recording and stimulation chips.
- Models of other biological cells or organs (cardiac pacemaker cell, cochlea).
- Works that mention CORDIC only as something they compare against in a non-spiking network.
- Theses (the journal papers derived from them are covered).
- Works whose title and abstract do not contain the word CORDIC, even when the full text does (section 6).

**Screening steps:** (1) all records of all sources were merged by DOI; (2) a record went to screening when CORDIC is visible in its title or abstract, or when it is a hit of an OpenAlex title/abstract query (OpenAlex searches some abstracts that it does not deliver); (3) records with no spiking or biological keyword in title and abstract were excluded after a check of their titles (keyword list in `scripts/triage.py`); (4) the remaining records were read one by one (title and abstract) and decided; the decisions are in `raw/screening_decisions.tsv`.

## 3. Queries and numbers

*hits* = number reported by the database; *retrieved* = records downloaded; *kept* = retrieved records that are in the final set (held or new); *new* = kept records that we did not hold.

### 3.1 OpenAlex, title and abstract (all hits retrieved)

| id | query | topic expression (stemmed) | hits | retrieved | kept | new |
|---|---|---|---|---|---|---|
| Q01 | CORDIC spiking neural network | `spiking neural network` | 16 | 16 | 14 | 5 |
| Q02 | CORDIC spiking neuron | `spiking neuron` | 21 | 21 | 19 | 10 |
| Q03 | CORDIC neuromorphic | `neuromorphic` | 23 | 23 | 20 | 12 |
| Q04 | CORDIC STDP | `STDP` | 7 | 7 | 5 | 0 |
| Q05 | CORDIC spike-timing-dependent plasticity | `spike timing dependent plasticity` | 5 | 5 | 4 | 0 |
| Q06 | CORDIC Izhikevich | `Izhikevich` | 10 | 10 | 9 | 6 |
| Q07 | CORDIC Hodgkin-Huxley | `Hodgkin Huxley` | 10 | 10 | 10 | 7 |
| Q08 | CORDIC adaptive exponential integrate-and-fire | `adaptive exponential integrate and fire` | 4 | 4 | 4 | 4 |
| Q09 | CORDIC FitzHugh-Nagumo | `FitzHugh Nagumo` | 3 | 3 | 3 | 2 |
| Q10 | CORDIC Hindmarsh-Rose | `Hindmarsh Rose` | 2 | 2 | 2 | 1 |
| Q11 | CORDIC Morris-Lecar | `Morris Lecar` | 2 | 2 | 2 | 2 |
| Q12 | CORDIC Wilson neuron | `Wilson neuron` | 2 | 2 | 2 | 1 |
| Q13 | CORDIC astrocyte | `astrocyte` | 3 | 3 | 1 | 1 |
| Q14 | CORDIC neuron model FPGA | `neuron model FPGA` | 36 | 36 | 30 | 19 |
| Q15 | CORDIC leaky integrate-and-fire | `leaky integrate and fire` | 1 | 1 | 1 | 0 |
| Q16 | CORDIC synapse | `synapse` | 3 | 3 | 1 | 0 |
| Q17 | CORDIC central pattern generator | `central pattern generator` | 1 | 1 | 1 | 0 |
| Q18 | CORDIC cerebellar | `cerebellar` | 1 | 1 | 1 | 0 |
| Q19 | CORDIC neural population FPGA | `neural population FPGA` | 0 | 0 | 0 | 0 |
| Q20 | multiplierless CORDIC neuron | `multiplierless neuron` | 5 | 5 | 5 | 3 |
| Q21 | CORDIC Rulkov | `Rulkov` | 2 | 2 | 2 | 1 |
| Q22 | CORDIC memristive / memristor | `memristive OR memristor` | 6 | 6 | 2 | 1 |
| Q23 | CORDIC glia / glial / neuro-glial | `glia OR glial OR neuroglial` | 1 | 1 | 1 | 0 |
| Q24 | CORDIC bursting | `bursting` | 5 | 5 | 2 | 1 |
| Q25 | CORDIC retina / retinal | `retina OR retinal` | 0 | 0 | 0 | 0 |
| Q26 | CORDIC hippocampus / hippocampal | `hippocampus OR hippocampal` | 0 | 0 | 0 | 0 |
| Q27 | CORDIC integrate-and-fire | `integrate and fire` | 6 | 6 | 6 | 4 |
| Q28 | CORDIC synaptic / plasticity | `synaptic OR plasticity` | 9 | 9 | 7 | 1 |
| Q29 | CORDIC spike | `spike` | 27 | 27 | 23 | 12 |
| Q30 | CORDIC biological / bio-inspired / brain-inspired / biomimetic | `biological OR biologically OR bioinspired OR "bio-inspired" OR "brain-inspired" OR biomimetic` | 40 | 40 | 29 | 18 |
| Q31 | CORDIC thalamic / basal ganglia / cortical / Purkinje | `thalamic OR thalamocortical OR "basal ganglia" OR cortical OR Purkinje OR cerebellum` | 5 | 5 | 4 | 2 |
| Q32 | CORDIC neuron (superset) | `neuron` | 61 | 61 | 39 | 26 |
| Q33 | CORDIC neuronal / neurons / neural oscillator etc. (superset 'neuronal OR neurons') | `neuronal OR neurons` | 63 | 63 | 40 | 27 |
| Q34 | CORDIC neural (superset; also returns the non-spiking neural-network field) | `neural` | 147 | 147 | 24 | 14 |
| Q35 | "coordinate rotation digital computer" + (neuron OR spiking OR neuromorphic OR synapse OR synaptic) | `"coordinate rotation digital computer" (neuron OR spiking OR neuromorphic OR synapse OR synaptic)` | 35 | 35 | 24 | 12 |

Sum of hits over the 35 queries: 562 (with repeats).

### 3.2 Semantic Scholar

| id | endpoint | query | total reported | retrieved | with CORDIC in title/abstract | kept | new |
|---|---|---|---|---|---|---|---|
| S01 | paper/search | `CORDIC spiking neural network` | 28636 | 100 | 6 | 6 | 0 |
| S02 | paper/search | `CORDIC spiking neuron` | 99193 | 100 | 13 | 13 | 6 |
| S03 | paper/search | `CORDIC neuromorphic` | 542427 | 100 | 20 | 19 | 10 |
| S04 | paper/search | `CORDIC STDP` | 518330 | 100 | 6 | 6 | 1 |
| S06 | paper/search | `CORDIC Izhikevich` | 515624 | 100 | 17 | 12 | 9 |
| S07 | paper/search | `CORDIC Hodgkin-Huxley` | 7600 | 100 | 7 | 8 | 5 |
| S09 | paper/search | `CORDIC FitzHugh-Nagumo` | 4252 | 100 | 3 | 3 | 2 |
| S10 | paper/search | `CORDIC Hindmarsh-Rose` | 32809 | 100 | 2 | 2 | 1 |
| S11 | paper/search | `CORDIC Morris-Lecar` | 2336 | 100 | 2 | 2 | 2 |
| S12 | paper/search | `CORDIC Wilson neuron` | 81608 | 100 | 4 | 4 | 2 |
| S13 | paper/search | `CORDIC astrocyte` | 609558 | 100 | 1 | 1 | 1 |
| S14 | paper/search | `CORDIC neuron model FPGA` | 13892 | 100 | 31 | 25 | 17 |
| S16 | paper/search | `CORDIC synapse` | 639130 | 100 | 0 | 0 | 0 |
| S17 | paper/search | `CORDIC central pattern generator` | 12577 | 100 | 1 | 1 | 0 |
| S18 | paper/search | `CORDIC cerebellar` | 637315 | 100 | 1 | 1 | 0 |
| SB1 | paper/search/bulk | `cordic + (spiking / neuromorphic / stdp / izhikevich / hodgkin / "integrate and fire" / fitzhugh / hindmarsh / "morris lecar" / rulkov / astrocyte / synapse / synaptic / plasticity / neuron / neurons / neuronal) + (fpga / vlsi / asic / multiplierless / "field programmable" / verilog / "hardware implementation" / "digital implementation" / "digital hardware" / "digital realization" / "digital design")` | 107 | 107 | 46 | 41 | 26 |
| SB2 | paper/search/bulk | `"coordinate rotation digital computer" + (spiking / neuromorphic / neuron / neurons / neuronal / synapse / synaptic / stdp)` | 33 | 33 | 30 | 25 | 13 |

Not completed (HTTP 429 on every attempt): S05, S08, S15, S19, S20, S21, S22, S23, S24. Their query strings are in `scripts/run_s2.py`.


### 3.3 Crossref (100 best-ranked records per query)

| id | query | total reported (fuzzy) | retrieved | with CORDIC in title/abstract | kept | new |
|---|---|---|---|---|---|---|
| C01 | `CORDIC spiking neural network` | 1594403 | 100 | 2 | 2 | 0 |
| C02 | `CORDIC spiking neuron` | 51820 | 100 | 3 | 2 | 2 |
| C03 | `CORDIC neuromorphic` | 13911 | 100 | 34 | 3 | 2 |
| C04 | `CORDIC STDP` | 1539 | 100 | 39 | 6 | 1 |
| C05 | `CORDIC spike-timing-dependent plasticity` | 552165 | 100 | 0 | 0 | 0 |
| C06 | `CORDIC Izhikevich` | 1161 | 100 | 50 | 9 | 6 |
| C07 | `CORDIC Hodgkin-Huxley` | 27556 | 100 | 1 | 2 | 2 |
| C08 | `CORDIC adaptive exponential integrate-and-fire` | 618581 | 100 | 7 | 3 | 3 |
| C09 | `CORDIC FitzHugh-Nagumo` | 4873 | 100 | 2 | 2 | 1 |
| C10 | `CORDIC Hindmarsh-Rose` | 79334 | 100 | 1 | 1 | 1 |
| C11 | `CORDIC Morris-Lecar` | 98559 | 100 | 0 | 1 | 1 |
| C12 | `CORDIC Wilson neuron` | 251658 | 100 | 46 | 12 | 11 |
| C13 | `CORDIC astrocyte` | 9161 | 100 | 26 | 1 | 1 |
| C14 | `CORDIC neuron model FPGA` | 2520861 | 100 | 83 | 7 | 6 |
| C15 | `CORDIC leaky integrate-and-fire` | 151544 | 100 | 0 | 0 | 0 |
| C16 | `CORDIC synapse` | 11975 | 100 | 10 | 0 | 0 |
| C17 | `CORDIC central pattern generator` | 871066 | 100 | 7 | 1 | 0 |
| C18 | `CORDIC cerebellar` | 23926 | 100 | 83 | 1 | 0 |
| C19 | `CORDIC neural population FPGA` | 1288255 | 100 | 99 | 3 | 1 |
| C20 | `multiplierless CORDIC neuron` | 39750 | 100 | 58 | 13 | 11 |
| C21 | `CORDIC Rulkov neuron` | 39601 | 100 | 34 | 12 | 10 |
| C22 | `CORDIC memristive neuron` | 45900 | 100 | 8 | 4 | 3 |
| C23 | `CORDIC neuron digital implementation` | 1704216 | 100 | 86 | 7 | 7 |
| C24 | `CORDIC synaptic plasticity hardware` | 164097 | 100 | 18 | 1 | 1 |

### 3.4 Citation following on OpenAlex (seeds: the 21 held application papers)

| seed (OpenAlex record of) | citing works | with CORDIC in title/abstract | kept | new | references | with CORDIC in title/abstract | kept | new |
|---|---|---|---|---|---|---|---|---|
| abdelhafez2024efficient | 2 | 0 | 0 | 0 | 29 | 0 | 0 | 0 |
| bahrami2024digital | 19 | 1 | 0 | 0 | 52 | 8 | 2 | 0 |
| bonabi2014fpga | 114 | 3 | 4 | 1 | 33 | 2 | 3 | 3 |
| chen2026efficient | 0 | 0 | 0 | 0 | 29 | 1 | 1 | 0 |
| haghiri2026realtime | 5 | 2 | 3 | 3 | 41 | 5 | 4 | 3 |
| hao2019efficient | 5 | 2 | 0 | 0 | 53 | 0 | 0 | 0 |
| hao2021cordic | 11 | 3 | 2 | 1 | 51 | 9 | 5 | 3 |
| heidarpur2019cordic | 169 | 31 | 17 | 10 | 62 | 3 | 2 | 2 |
| huo2026anpot | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 |
| khoyratee2019optimized | 56 | 2 | 2 | 1 | 94 | 2 | 1 | 0 |
| kumar2026relance | 3 | 0 | 0 | 0 | 15 | 6 | 4 | 3 |
| nazari2024efficient | 13 | 2 | 2 | 0 | 39 | 1 | 1 | 1 |
| seyedbarhagh2023deep | 5 | 1 | 0 | 0 | 61 | 11 | 4 | 2 |
| sheng2024energy | 1 | 0 | 0 | 0 | 33 | 4 | 3 | 1 |
| udeji2022fpga | 8 | 0 | 0 | 0 | 19 | 3 | 3 | 2 |
| wang2026adaptive | 0 | 0 | 0 | 0 | 37 | 5 | 2 | 1 |
| wu2021efficient | 99 | 12 | 4 | 2 | 38 | 8 | 2 | 1 |
| wu2025efficient | 2 | 0 | 0 | 0 | 24 | 2 | 1 | 0 |
| yang2019digital | 8 | 0 | 0 | 0 | 27 | 1 | 0 | 0 |
| zakaleh2026lowpower | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| zhang2020lowcost | 62 | 1 | 1 | 0 | 28 | 2 | 2 | 1 |

Totals: 582 citing records and 772 reference records (with repeats). The seed keys are the working labels of `raw/seeds_held.tsv`; `already_held.csv` gives the BibTeX key of each DOI.

### 3.5 OpenAlex full-text check (not used for inclusion)

| id | query | hits | retrieved |
|---|---|---|---|
| F01 | full text mentions CORDIC; title/abstract on spiking learning (STDP, plasticity, learning rule) — `fulltext.search.exact:cordic,title_and_abstract.search:(STDP OR plasticity OR "learning rule" OR "on-chip learning" OR "online learning") AND (spiking OR neuromorphic OR synapse OR synaptic),from_publication_date:2008-01-01` | 36 | 36 |
| F02 | full text mentions CORDIC; title/abstract on spiking neuron hardware — `fulltext.search.exact:cordic,title_and_abstract.search:(spiking OR neuromorphic OR Izhikevich OR "Hodgkin Huxley" OR "integrate and fire" OR astrocyte OR "neuron model") AND (FPGA OR hardware OR digital OR ASIC OR VLSI OR chip),from_publication_date:2008-01-01` | 152 | 152 |

## 4. Screening flow

| step | records |
|---|---|
| unique records from all sources (merged by DOI) | 4210 |
| with CORDIC visible in title or abstract, or hit of an OpenAlex title/abstract query | 436 |
| of these: no spiking or biological keyword in title and abstract, excluded after a title check | 352 |
| read one by one (title and abstract) | 84 |
|   kept, already held | 16 |
|   kept, new | 31 |
|   excluded | 37 |

Exclusion reasons of the records that were read:

| reason | records |
|---|---|
| non-spiking neural network (activation function, MAC, softmax, LSTM/DNN; includes one erratum and two works that only compare against CORDIC) | 16 |
| signal processing, instrumentation or classifier use of CORDIC (neural recording/stimulation SoCs, FFT, sensors, SVM, radar, SLAM) | 15 |
| CORDIC arithmetic or software only | 2 |
| other biological model, not a neuron, synapse or glia model (cardiac pacemaker cell, cochlea) | 2 |
| thesis (the derived journal papers are covered) | 2 |

## 5. Result

- **31 additional works** (`additional_works.csv`, `additional_works.md`), all verified at Crossref by DOI.
- Of the 21 held application papers, 16 are found by the title/abstract search. The other 5 do not have the word CORDIC in title or abstract (`already_held.csv`, column `cordic_in_title_or_abstract`).
- Channels that find the 31 new works: OpenAlex title/abstract queries 30, Semantic Scholar 26, Crossref 19, citation following 18. Not found by the OpenAlex queries: heidarpur2020cordic.
- Number of queries: 35 OpenAlex title/abstract queries, 17 Semantic Scholar queries completed (9 not completed), 24 Crossref queries, 21 forward and 21 backward citation listings, 2 full-text queries.

## 6. Limitations

- **The criterion is title and abstract only.** 5 of our 21 held papers use CORDIC without saying so in the title or abstract, so the search cannot be complete for such works. `fulltext_mentions.csv` lists 106 further works whose full text, as indexed by OpenAlex, contains the word CORDIC while title and abstract do not. They were not read. Many of them will only cite a CORDIC paper. OpenAlex indexes the full text of a part of the literature only.

- OpenAlex does not deliver every abstract that it searches. One kept work (`wang2027anesthesia`) could not be read: no database gave us its abstract. It is marked in the table.

- Semantic Scholar and Crossref rank fuzzily; only the 100 best-ranked records per query were taken there. The exhaustive part of the search is the OpenAlex title/abstract part and the citation following.

- The search starts in 2008 (filter of the task). The backward citation following has no date limit; it gave no kept work before 2008.

- OpenAlex gives a keyless client a daily budget that is shared by the network address (1000 credits; a search costs 10, a filter listing 1). The run used 422 logged credits plus about 40 in manual tests.

## 7. Files

| file | content |
|---|---|
| `scripts/run_openalex.py`, `run_s2.py`, `run_crossref.py`, `snowball.py` | the queries |
| `scripts/pool.py`, `triage.py`, `make_tables.py`, `make_log.py`, `make_bib.py`, `verify_bg.py` | merging, screening lists, tables, this log, BibTeX |
| `raw/openalex/Q*.json`, `raw/s2/*.json`, `raw/crossref_q/*.json`, `raw/openalex_cites/`, `raw/openalex_refs/` | raw answers of the databases |
| `raw/openalex/_calls.tsv`, `raw/s2/_calls.tsv` | time and URL of each call |
| `raw/pool.json`, `raw/triage_S_v1.txt`, `raw/screening_decisions.tsv` | merged candidates, the records that were read, the decisions |
| `raw/abstracts/` | abstracts taken from publisher pages |
| `evidence/*.json`, `evidence/other/` | Crossref record of every DOI used; PubMed, Open Library and project-page evidence |


## 8. Counting for the paper (version 2, 2026-12-06)

- The paper keeps 30 of the 31 publications of section 5: `vakil2022hyperbolic` (a CORDIC unit without a neuron model,
  flagged "borderline" above) falls under the exclusion rule "an arithmetic unit without a neuron model".
- 21 + 30 = 51 publications. 5 of them are conference versions of other works in the list (`heidarpur2020cordic` of
  `heidarpur2019cordic`, `khoyratee2018realtime` of `khoyratee2019optimized`, `seyedbarhagh2021calcium` of
  `seyedbarhagh2023deep`, `li2021adex` of `shen2026adex`, `peng2021izhikevich` of `wang2022izhikevich`), so the list
  describes 46 distinct works. In 2 of them CORDIC is only a baseline (`zhang2020lowcost`, `majidifar2026rulkov`);
  in the other 44, CORDIC computes a term of a neuron, a synapse or a learning rule.
- `wang2027anesthesia` is counted, classified from its title (no abstract available); it is marked in the paper.
- The 21 works read in full were collected by one of the authors at the start of the project, for a first comparison
  table (not by a logged database search); the database search of this log confirmed 16 of them.
