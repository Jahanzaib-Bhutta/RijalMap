# Software Requirements Specification (SRS)

## RijalMap — An Isnad Visualizer with Individual Narrator Search and Student–Teacher Lookup

| Field | Detail |
| --- | --- |
| Document version | 1.0 |
| Date | 1 January 2027 |
| Prepared by | Muhammad Jahanzaib Bhutta |
| Course / supervisor | _to be filled in_ |
| Repository | https://github.com/Jahanzaib-Bhutta/RijalMap |
| System version covered | 0.2 (hadith graph + Narrators tab) |

---

## 1. Introduction

### 1.1 Purpose

This document specifies the requirements for **RijalMap**, a web application that helps a reader
check the chain of narrators (*isnad*) of a hadith against a narrator dictionary dataset.
It covers the complete system as of version 0.2: the original hadith-graph view, and the two
features added in this version — **individual narrator searching** and **individual
student–teacher lookup** — presented as a separate tab reached from the navigation bar.

The intended readers are the developer, the project supervisor/examiner, and any future
contributor who needs to know what the system must do, what it deliberately does not do, and
how each requirement is verified.

### 1.2 Scope

RijalMap lets a user:

1. pick a hadith book and number (or search the hadith text in English or Arabic) and see every
   narrator of that hadith as a directed teacher → student graph, with each link coloured by
   what the dataset records;
2. search for an **individual narrator** by name (Latin or Arabic) and open a profile showing
   their dictionary entry, their complete recorded teacher and student lists, and the chains
   they appear in;
3. perform a **student–teacher lookup** for one specific pair of narrators: whether the
   dictionary records that teacher → student link, whether the recorded dates contradict it,
   whether the reverse link is recorded, and in how many chains the two narrators sit next to
   each other.

**Out of scope.** RijalMap is a *checking aid*, not an authority. It does not grade hadith,
does not rule on the reliability of any narrator, does not issue fatwas, and does not replace
the classical rijal literature. A link coloured amber ("not recorded") means the dataset does
not list the pair — it does **not** mean the link is false. The dictionary's grade label is
displayed for information only and never influences any colour or result. User accounts,
editing the dataset through the web interface, and AI-generated judgements are also out of
scope for this version.

### 1.3 Definitions and abbreviations

| Term | Meaning |
| --- | --- |
| Isnad | The chain of narrators through whom a hadith was transmitted. |
| Rijal | The biographical study of hadith narrators. |
| Narrator / rawi | One person in a chain; one row of the narrator dictionary. |
| Teacher / student | In a chain, the earlier narrator (teacher) transmitted to the later one (student). |
| Dictionary | The narrator dataset (`all_rawis.csv`) loaded into the `narrators` table. |
| Recorded link | A teacher–student pair listed in either narrator's dictionary entry. |
| Chain / entry | One row of the hadith dataset = one chain. Several entries can share a book + number. |
| AH / BH | Hijri year / years before the Hijra (stored as a negative year). |
| SRS | Software Requirements Specification (this document). |
| API | The HTTP JSON interface served by the backend (Section 3.3). |

### 1.4 References

1. IEEE Std 830-1998, *Recommended Practice for Software Requirements Specifications* (structure followed loosely).
2. RijalMap repository README — setup, run instructions, and API summary.
3. Dataset files used by the importer: `all_rawis.csv` (narrators) and `all_hadiths_clean.csv` (hadith entries), Kaggle-sourced; not committed to the repository because of size.
4. `data/import_report.txt` in the repository — row counts from the production import (Section 3.4.3).

### 1.5 Overview of the document

Section 2 describes the product as a whole: its context, main functions, users, operating
environment, constraints and assumptions. Section 3 gives the specific requirements —
functional requirements (numbered FR-xx), use cases, external interfaces, data requirements,
the link-classification rules, non-functional requirements, and error handling. Section 4 maps
every functional requirement to the endpoint and test that verify it. Section 5 lists known
limitations and future work.

---

## 2. Overall Description

### 2.1 Product perspective

RijalMap is a self-contained, single-server web application. A Python/FastAPI backend serves
both the JSON API and a static single-page frontend (HTML/CSS/JavaScript with the Cytoscape.js
graph library, vendored locally so no CDN is required). All data lives in a PostgreSQL
database populated by a command-line importer from two CSV files. There are no user accounts
and no third-party services at runtime; the only external dependency is the database.

```
Browser (two tabs: Hadith graph | Narrators)
        |  HTTP / JSON
FastAPI app (rijalmap.api)
        |
Repository (rijalmap.repository)  ----  LinkClassifier (pure logic)
        |  SQL (SQLAlchemy)
PostgreSQL: narrators, narrator_relations, hadith_entries, chain_members
        ^
Importer (rijalmap.importer.load)  <--  all_rawis.csv, all_hadiths_clean.csv
```

The frontend has two tabs in the top navigation bar:

- **Hadith graph** — book + number lookup, hadith text search, the coloured isnad graph, a
  legend, a summary panel, and a click-detail panel for nodes and links.
- **Narrators** — individual narrator search, the narrator profile, and the student–teacher
  lookup panel.

The tabs are connected: clicking a narrator in the graph (or in a teacher/student list) opens
that narrator's profile in the Narrators tab, and clicking a chain in a profile or a lookup
result opens that chain in the Hadith graph tab.

### 2.2 Product functions (summary)

| # | Function |
| --- | --- |
| F1 | Show the merged isnad graph for a book + hadith number, links coloured by evidence. |
| F2 | Search hadith text (English/Arabic full-text) and open the exact entry found. |
| F3 | Inspect one narrator or one link from the graph. |
| F4 | Search narrators individually by name and disambiguate same-name narrators. |
| F5 | View a narrator profile: dates, label, full teacher/student lists, chain appearances. |
| F6 | Look up one student–teacher pair and report the recorded evidence for that link. |
| F7 | Import the CSV datasets into PostgreSQL with a written import report. |
| F8 | Run diagnostics over the imported data (statistics, contradictions, duplicates, …). |
| F9 | Print a chain from the command line. |

### 2.3 User classes

| User | Description | Needs |
| --- | --- | --- |
| Student / researcher | Studying hadith or rijal; the primary user. | Fast, honest checking of chains and individual narrators; clear warnings where the data is weak. |
| Supervisor / examiner | Assessing the project. | A runnable system, documented requirements, tests, and honest stated limits. |
| Developer / maintainer | Extending the system. | A small, readable codebase; one module owning all SQL; pure classification logic that is unit-testable without a database. |

All users are anonymous; there is no login and no role-based access in this version.

### 2.4 Operating environment

- **Server:** Python 3.11+; FastAPI + Uvicorn; SQLAlchemy; NetworkX (graph building); psycopg2.
- **Database:** PostgreSQL (developed and deployed against PostgreSQL; connection via
  `DATABASE_URL` or `DB_USER`/`DB_PASSWORD`/`DB_HOST`/`DB_PORT`/`DB_NAME` in a `.env` file).
- **Client:** Any modern desktop or mobile browser. The layout collapses to a single column
  below 860 px width.
- **Deployment:** A `render.yaml` blueprint is provided for Render (web service +
  `DATABASE_URL` environment variable). The database must already be populated by the
  importer; the raw CSVs are not part of the deployment.
- **Development:** Windows or Linux; the README documents the Windows `cmd` workflow.

### 2.5 Design and implementation constraints

1. **Honesty constraint (binding).** Colours and lookup results describe only what the dataset
   records. The system must never present "not recorded" as "false", never grade a hadith or a
   narrator, and must show the evidence (dates, dictionary text) behind a contradicted link.
2. The dictionary grade label must not influence classification.
3. Secrets live in `.env` / environment variables, never in code or in the repository.
4. The importer drops and recreates its tables; it must only be pointed at a database the
   operator is willing to rebuild. Tests likewise require a throwaway database.
5. A narrator ID present in a chain but missing from the dictionary must stay in the chain
   (grey "unidentified" link), never be silently dropped — hence `chain_members.narrator_id`
   deliberately has no foreign key.
6. Stage-2-style shortcuts are not permitted in classification: approximate dates
   ("~60 AH", "103 AH or after", "94 AH or 104 AH") must be read before a link is called
   impossible (Section 3.5).

### 2.6 Assumptions and dependencies

- The two Kaggle CSVs are the source of truth; their known defects (Section 5) are surfaced,
  not hidden.
- Hadith numbers in the dataset mostly match printed books, but some do not; the system flags
  suspect numbers and offers text search as the reliable route to an exact entry.
- Only ~1.6% of narrators have a birth year, so date-contradicted (red) links are rare by
  nature; absence of red is not evidence of correctness.
- The operator supplies a PostgreSQL database and runs the importer once before first use.

---

## 3. Specific Requirements

### 3.1 Functional requirements

Priority key: **M** = must have (this version is incomplete without it), **S** = should have.

#### 3.1.1 Navigation

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-01 | The top navigation bar shall contain two tabs, **Hadith graph** and **Narrators**; selecting a tab shows that view and hides the other, without a page reload. The selected tab shall be visibly marked and exposed to assistive technology (`role="tab"`, `aria-selected`). | M |
| FR-02 | Moving between tabs shall preserve state: a graph already drawn, a profile already open, and a completed lookup remain as they were when the user returns. | S |
| FR-03 | Cross-links shall connect the tabs: a narrator named in the graph or in a teacher/student list opens their profile; a chain named in a profile or lookup result opens in the graph tab. | M |

#### 3.1.2 Hadith graph (existing function, retained)

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-04 | The user shall be able to choose a book from the list of sources present in the database and enter a hadith number; the system shall draw **all** chains stored under that book + number merged into one directed teacher → student graph. | M |
| FR-05 | Each link shall be coloured by the classification rules of Section 3.5, with a legend explaining every colour and a standing note that colours are not a ruling. | M |
| FR-06 | The summary panel shall report chain/narrator/link counts, counts per link status, narrators shared between chains, and warnings (suspect number, multiple entries under one number, chains without narrators, loops, links needing manual verification). | M |
| FR-07 | The user shall be able to search the hadith text (English or Arabic, minimum 3 characters) and open the exact dataset entry a result came from, regardless of its stated number. | M |
| FR-08 | Clicking a link shall show its status, teacher, student, chain count and the reason for its colour. Clicking a narrator shall show their dates, dictionary label, and recorded teachers/students, with a route to the full profile (FR-03). | M |
| FR-09 | An unknown book + number shall produce a clear "not found" message naming what was asked for, not an empty graph or a server error. | M |

#### 3.1.3 Individual narrator searching (new in 0.2)

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-10 | In the Narrators tab, the user shall be able to search narrators by name, in Latin script or Arabic script (names in the dictionary contain both). | M |
| FR-11 | Every word typed must match the name (AND semantics), so adding words narrows the results — the main tool for separating same-name narrators. Matching is case-insensitive and substring-based; `%` and `_` typed by the user are treated as literal characters, not wildcards. | M |
| FR-12 | Queries shorter than 2 characters shall be rejected with a validation message; the API shall cap the query at 200 characters and results at 50 (default 20). | M |
| FR-13 | Each result shall show enough to disambiguate: the name, birth/death dates as recorded (or "not recorded"), and the counts of recorded teachers, recorded students, and chain appearances. | M |
| FR-14 | Results shall be ranked with names **starting with** the query first, then by chain appearances (most frequent first), so the well-known narrator of a shared name surfaces first. | S |
| FR-15 | A search with no matches shall say so and suggest trying fewer words or the Arabic spelling. | S |

#### 3.1.4 Narrator profile (new in 0.2)

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-16 | Opening a narrator shall show a profile: full dictionary name, birth and death text as recorded, dictionary label (with the standing note that it never changes a colour and is not a ruling), and dictionary ID. | M |
| FR-17 | The profile shall list the narrator's **recorded teachers** and **recorded students** with their totals. Lists longer than one page (50) shall offer "Show more" paging; lists longer than 8 shall offer a name filter that queries the server (so filtering covers the whole list, not just the loaded page). | M |
| FR-18 | Every teacher/student in the lists shall be clickable to open that person's profile, so the user can walk the transmission network person by person. Each entry shall also offer a "check link" action that runs the student–teacher lookup (3.1.5) for exactly that pair. | M |
| FR-19 | The profile shall show how many chains the narrator appears in, with a sample (10) of those entries — book, number, text snippet — each openable in the graph tab. | M |
| FR-20 | The profile shall offer "Use as teacher in lookup" and "Use as student in lookup" actions that fill the lookup panel. | S |
| FR-21 | A narrator ID not in the dictionary shall return 404 with a plain-language message. | M |

#### 3.1.5 Individual student–teacher lookup (new in 0.2)

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-22 | The lookup panel shall let the user pick **one teacher** and **one student**, each chosen from live name-search results (same search as FR-10–FR-14), so the pair is always two identified dictionary narrators — never free-typed names that might match several people. | M |
| FR-23 | The "Check this link" action shall be disabled until both a teacher and a student are picked. Each pick can be cleared and re-picked. | M |
| FR-24 | The result shall report, for the ordered pair teacher → student: (a) the classification status and colour (Section 3.5) with its reason; (b) whether the dictionary records the pair; (c) whether the **reverse** pair (student → teacher) is recorded, which often exposes a swapped or confused identity; (d) in how many chains the two sit **next to each other** in that order, with a sample of those entries openable in the graph tab. | M |
| FR-25 | A "not recorded" result shall carry the standing caution that absence from the dataset does not make the link false and that manual verification in rijal sources is required. | M |
| FR-26 | Teacher and student being the same narrator shall be rejected (HTTP 400, plain-language message); an ID not in the dictionary shall return 404. | M |

#### 3.1.6 Data management and command-line tools (existing, retained)

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-27 | The importer shall load the narrator CSV then the hadith CSV into PostgreSQL, drop/recreate the four tables, build indexes after the bulk load, and write `data/import_report.txt` with loaded/dropped counts per category. | M |
| FR-28 | The importer shall drop exact duplicate hadith rows and junk-numbered rows, keep distinct rows that share a dataset ID, and count (not hide) relations pointing at unknown narrator IDs, self-pairs, chains without narrators, and chain members missing from the dictionary. | M |
| FR-29 | Diagnostics shall be available from the command line: `stats`, `contradicted`, `alignment`, `numbers`, `duplicates`. | S |
| FR-30 | A CLI shall print one hadith's chains with per-link status marks. | S |

### 3.2 Use cases

| ID | Use case | Main flow | Requirements |
| --- | --- | --- | --- |
| UC-01 | Check a hadith's chain | Choose book → enter number → read graph, legend, warnings → click links/narrators for reasons. | FR-04–FR-09 |
| UC-02 | Find a hadith by its words | Type text (EN/AR) → pick result → graph of that exact entry. | FR-07 |
| UC-03 | Find one narrator | Narrators tab → type name (Latin/Arabic) → compare dates/counts → open profile. | FR-10–FR-15 |
| UC-04 | Study a narrator's circle | Profile → filter/page teachers and students → click through to their profiles → open chains they appear in. | FR-16–FR-21 |
| UC-05 | Verify one student–teacher link | Pick teacher and student (or "check link" from a profile) → read status, recorded/reverse/chains-together evidence → open a chain where they appear together. | FR-22–FR-26 |
| UC-06 | (Re)build the database | Run importer with the two CSVs → read import report. | FR-27, FR-28 |

### 3.3 External interface requirements

#### 3.3.1 User interface

- Single page, two tabs in the top navigation bar (FR-01). The Hadith graph tab keeps the
  book/number form and text-search form in a controls bar under the nav bar; the Narrators tab
  has a left column (narrator search + student–teacher lookup) and a profile column.
- Colours are consistent everywhere a status appears (graph edges, legend, lookup result):
  green solid = recorded, red dashed = contradicted, amber dashed = not recorded,
  grey dotted = unidentified. Colour is always paired with a text label, never used alone.
- Arabic text is rendered right-to-left where it is hadith text; narrator names show the Latin
  part in compact lists and the full name (Latin + Arabic) on the profile.
- Errors and notices appear in a single notice bar; form validation messages name the problem
  in plain language.

#### 3.3.2 Software interfaces (HTTP JSON API)

Base: same origin as the page. All responses are JSON except `/` and `/static/*`.

| Endpoint | Purpose | Key parameters / response |
| --- | --- | --- |
| `GET /api/sources` | Books in the database | `{sources: [...]}` |
| `GET /api/graph/{source}/{hadith_no}` | Merged graph for book + number | Cytoscape elements + summary + entries; 404 if none |
| `GET /api/graph/entry/{entry_id}` | Graph for one dataset row | as above |
| `GET /api/search` | Hadith text search | `q` (3–200 chars), optional `source`, `limit` 1–30 |
| `GET /api/narrators/search` | **Narrator search (new)** | `q` (2–200 chars), `limit` 1–50 (default 20); results include dates, grade, `teachers_total`, `students_total`, `chain_appearances` |
| `GET /api/narrator/{id}` | **Narrator profile (extended)** | entry + `relations` (teachers/students, `relations_limit` 1–200) + `entries` (chain appearances, `entries_limit` 0–50); 404 if unknown |
| `GET /api/narrator/{id}/relations` | **Full teacher/student list (new)** | `kind=teachers\|students`, optional name filter `q`, `limit` 1–200, `offset` ≥ 0; returns `total` (matching count) + page of items with dates/grade |
| `GET /api/relation` | **Student–teacher lookup (new)** | `teacher_id`, `student_id`; returns both narrators, `status`, `reason`, `recorded`, `reverse_recorded`, `chains_together`, sample `entries`; 400 if same person, 404 if unknown |

Validation failures return HTTP 422 with FastAPI's standard detail body; the frontend turns
these into "Please check what you typed."

#### 3.3.3 Hardware / communications interfaces

No specialised hardware. HTTP only; the app is expected to run behind the platform's TLS
termination when deployed. No outbound network calls are made at runtime.

### 3.4 Data requirements

#### 3.4.1 Entities

| Table | Contents | Key facts |
| --- | --- | --- |
| `narrators` | One row per dictionary entry: `narrator_id` (= `scholar_indx`), `name` (Latin + Arabic), `grade` (information only), `birth_year_ah`/`death_year_ah` (negative = BH, NULL = unknown), `birth_text`/`death_text` (original wording, shown as evidence). | PK `narrator_id` |
| `narrator_relations` | Teacher → student pairs listed in **either** narrator's dictionary entry. | PK (`teacher_id`, `student_id`), both FK to `narrators`; extra index on `student_id` for "who are X's teachers?" |
| `hadith_entries` | One row per dataset row = one chain: `entry_id` (row number), `dataset_hadith_id` (reference only, not unique), `source`, `chapter_no`, `chapter`, `hadith_no` (text, deliberately), `text_ar`, `text_en`. | PK `entry_id`; indexes on (`source`, `hadith_no`), dataset ID, and GIN full-text (English + Arabic) |
| `chain_members` | Ordered narrator list of one chain; position 1 = nearest the collector, last = the Companion. | PK (`entry_id`, `position`); **no FK** on `narrator_id` by design (constraint 2.5.5); index on `narrator_id` |

A name-search index on `lower(name)` supports prefix matching for FR-10/FR-14; substring
search over ~24k narrator rows is a sequential scan and is acceptable at this scale.

#### 3.4.2 Data integrity rules

- Relations pointing at narrator IDs absent from the dictionary are dropped at import and
  counted in the report (979 in the production import); self-pairs likewise (7).
- Exact duplicate hadith rows are dropped (28); rows with junk hadith numbers are skipped
  (71); distinct rows sharing a dataset ID are all kept (1,343 entries reuse an ID).
- Chain members whose ID is missing from the dictionary are kept and counted (2,051), becoming
  grey links rather than vanishing.

#### 3.4.3 Production data volumes (from `data/import_report.txt`)

24,326 narrators (387 with a birth year, 3,952 with a death year, 376 with both);
55,674 recorded relations; 34,342 hadith entries (Sahih Muslim 7,568; Sahih Bukhari 7,370;
Sunan an-Nasa'i 5,708; Sunan Abi Da'ud 5,260; Sunan Ibn Majah 4,227; Jami' al-Tirmidhi 4,209);
175,326 chain members; 96 entries without a chain.

### 3.5 Link classification rules (normative)

For an ordered pair teacher → student, exactly one status is assigned, checked in this order:

| Order | Status | Colour | Rule |
| --- | --- | --- | --- |
| 1 | `unidentified` | grey dotted | Either narrator ID is not in the dictionary; the link cannot be checked. |
| 2 | `contradicted` | red dashed | Both dates known **and firm**: teacher's death year is before the student's birth year. Approximate dates are read first: a death text saying "or after"/`>` or a birth text saying "before"/`<` defeats the contradiction; other approximations ("~", "or") require a gap of more than 5 years. The reason string quotes both dates and dictionary texts. |
| 3 | `recorded` | green solid | The dictionary lists the pair (in either entry) and no firm date contradicts it. |
| 4 | `not_recorded` | amber dashed | Not listed and not contradicted. **Not** evidence the link is false; manual verification required. |

The same classifier is used by the graph, the CLI, diagnostics and the student–teacher lookup,
so a pair can never be green in one place and amber in another.

### 3.6 Non-functional requirements

| ID | Category | Requirement |
| --- | --- | --- |
| NFR-01 | Performance | Narrator search, profile and pair lookup are single indexed/aggregate queries over ≤ ~175k rows and shall feel instant (< 1 s) on the production dataset. Graph building for one hadith number is bounded by its chains. |
| NFR-02 | Usability | A first-time user shall be able to complete UC-03 and UC-05 without instructions beyond the on-page hints. Every status is labelled in words, not colour alone. |
| NFR-03 | Accessibility | Tabs use proper tab semantics; all actions are reachable by keyboard; focus is visible; the graph canvas has an ARIA label; Escape closes the detail panel. |
| NFR-04 | Reliability | Read-only at runtime: no request mutates the database, so concurrent readers cannot corrupt data. Bad input yields 400/404/422, never a stack trace. |
| NFR-05 | Security | All SQL is parameterised (no string-built values); LIKE wildcards in user input are escaped; secrets come from the environment; no user accounts means no credential store to protect. |
| NFR-06 | Maintainability | One module (`repository.py`) owns all SQL; classification is pure logic with unit tests; the frontend is dependency-light vanilla JS with vendored Cytoscape. |
| NFR-07 | Portability | Runs on Windows (documented) and Linux; deployable via the provided Render blueprint once `DATABASE_URL` points at a populated PostgreSQL. |
| NFR-08 | Honesty / trust | The standing cautions (not a ruling; amber ≠ false; label never changes a colour) appear wherever a result could be misread as a judgement. |

### 3.7 Error handling

| Situation | Behaviour |
| --- | --- |
| Unknown book + number / entry / narrator ID | 404, message names the missing thing. |
| Query too short/long, bad `kind`, out-of-range limit/offset | 422 validation; frontend shows a plain-language prompt. |
| Teacher = student in lookup | 400, "Teacher and student must be two different narrators." |
| Search with no matches | 200 with an empty list; UI explains and suggests alternatives. |
| Database unreachable | Request fails; UI notice shows the failure instead of a blank page. (Operator error: check `.env`/`DATABASE_URL`.) |

---

## 4. Verification and Traceability

Automated tests live in `tests/`. API tests run against a throwaway PostgreSQL database
(`TEST_DATABASE_URL`) seeded from a 3-row real fixture plus synthetic narrators designed to
exercise the classifier (impossible dates, "or after" dates, approximate dates). The new
0.2 scenarios were additionally exercised end-to-end against a seeded local database during
development (search ranking, Arabic search, profile, filter/paging, recorded / reverse /
contradicted / not-recorded pair lookups, 400/404/422 paths, tab markup).

| Requirements | Endpoint(s) | Test(s) in `tests/test_api.py` unless noted |
| --- | --- | --- |
| FR-01, FR-03 | `/` (page) | `test_page_is_served` (tab + lookup markup present) |
| FR-04–FR-06, FR-09 | `/api/graph/...` | `test_graph_by_number_has_colours_and_entries`, `test_two_chains_merge_through_the_api`, `test_unknown_number_is_404`, `test_number_with_reused_dataset_id_is_flagged` |
| FR-07 | `/api/search`, `/api/graph/entry/...` | `test_text_search_finds_hadith_whatever_its_number`, `test_search_rules` |
| FR-08, FR-16, FR-19, FR-21 | `/api/narrator/{id}` | `test_narrator_details`, `test_narrator_profile_includes_chain_appearances` |
| FR-10–FR-15 | `/api/narrators/search` | `test_narrator_search_by_name` (Latin, multi-word, Arabic, no-match, too-short) |
| FR-17, FR-18 | `/api/narrator/{id}/relations` | `test_narrator_relations_list_filter_and_paging` |
| FR-22–FR-26 | `/api/relation` | `test_student_teacher_lookup` (recorded, reverse, same-person 400, unknown 404) |
| FR-27, FR-28 | importer | `tests/test_pipeline.py`, `tests/test_parsing.py` |
| Section 3.5 rules | classifier | `tests/test_classifier.py` (firm/approximate/bounded dates) |
| FR-29 | diagnostics | `tests/test_diagnostics.py` |

**Acceptance for version 0.2** is met when: the Narrators tab is reachable from the nav bar;
a narrator can be found by Latin and by Arabic name and their profile shows complete,
filterable teacher/student lists; a chosen teacher–student pair returns the four evidence
items of FR-24 with the correct status; and the test suite passes against a throwaway
PostgreSQL database.

---

## 5. Known Limitations and Future Work

### 5.1 Known limitations (stated, not hidden)

1. Only ~1.6% of narrators have a birth date, so red links are rare by nature; amber means
   "not recorded", not "wrong".
2. Some hadith numbers in the dataset do not match printed books (flagged in the page);
   text search opens the exact row and is the reliable route.
3. Chains can contain missing narrators or same-name mix-ups; red/amber links expose these
   rather than resolving them.
4. Narrator search is substring matching over the dictionary's name spellings; transliteration
   variants (e.g. "Uthman" vs "Usman", with/without "ibn/bin") must be tried by the user.
   There is no fuzzy/phonetic matching in this version.
5. The profile's chain-appearance sample is the first 10 entries, not a curated or complete
   list; the total count is always shown.
6. No user accounts, saved searches, or dataset editing; corrections require fixing the CSVs
   and re-importing.

### 5.2 Future work (candidates, not commitments)

- Fuzzy narrator search (trigram index via `pg_trgm`, transliteration normalisation).
- A narrator-centred mini-graph (teachers above, students below) on the profile.
- Common-teacher / common-student comparison for two narrators.
- Export of a profile or lookup result (print/PDF) for coursework.
- Hosting the populated database so the deployed site works without a manual import.

---

## Appendix A — Glossary of statuses

| Status | Plain meaning |
| --- | --- |
| Recorded (green) | The dictionary lists this teacher–student pair; no firm date contradicts it. |
| Contradicted (red) | Recorded firm dates make the link impossible as stored — usually a missing narrator or a same-name mix-up. Check the book. |
| Not recorded (amber) | The dictionary does not list the pair. Needs manual verification; **not** proof of falseness. |
| Unidentified (grey) | A narrator ID is missing from the dictionary, so nothing can be checked. |

## Appendix B — Document history

| Version | Date | Change |
| --- | --- | --- |
| 1.0 | 1 January 2027 | First complete SRS. Covers the hadith graph (0.1) plus individual narrator searching and student–teacher lookup in a nav-bar Narrators tab (0.2), including the fixed `render.yaml` deployment blueprint. |
