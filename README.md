# RijalMap

Pick a hadith book and number (or search the hadith text) and see every narrator of that hadith as a teacher -> student graph.
Each link is coloured by what the dataset records. This is a checking aid, not a ruling on narrators or hadith.

The page has two tabs (top nav bar):

- **Hadith graph** — book + number lookup, hadith text search, and the coloured isnad graph.
  Clicking a narrator in the graph opens their teachers/students, with a link to the full profile.
- **Narrators** — individual narrator search by name (Latin or Arabic), a full profile for each
  narrator (dates, dictionary label, complete teacher and student lists you can filter and walk
  through, and the chains they appear in), and a **student–teacher lookup**: pick one teacher and
  one student and RijalMap reports whether the dictionary records that link, whether the dates
  contradict it, whether the reverse link is recorded, and in how many chains the two sit next
  to each other.

The full requirements are in [docs/SRS.md](docs/SRS.md).

| Colour       | Meaning                                                         |
| ------------ | --------------------------------------------------------------- |
| green solid  | recorded in the dictionary, no firm date contradiction          |
| red dashed   | both dates known and firm, teacher died before student was born |
| amber dashed | not recorded in the dictionary (needs checking, not "false")    |
| grey dotted  | a narrator ID is not in the dictionary                          |

## Setup (once, from the repository root — the folder containing `src/` and this README)

Activate your venv, then:

1. `pip install -r requirements.txt`
2. `pip install -e .` — editable install. This is the step that makes `rijalmap`
   importable in every fresh terminal, so there is no `PYTHONPATH` to set or
   re-export after restarting VS Code, in any shell.
3. Copy `.env.example` to `.env` **in the repository root** and fill DB_USER,
   DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME (use a NEW database, e.g. `rijalmap_db_v2`).
   The app also finds this root `.env` when started from another folder.
4. Import (drops and recreates the tables, takes a few minutes):
   `python -m rijalmap.importer.load data/raw/all_rawis.csv data/raw/all_hadiths_clean.csv`
   (use your real CSV paths; narrators file first, hadith file second). It writes `data/import_report.txt`.

> Shell note: if you skip step 2, `PYTHONPATH` must be set per terminal, and the
> syntax differs — Git Bash: `export PYTHONPATH=src`, PowerShell:
> `$env:PYTHONPATH = "src"`, cmd: `set PYTHONPATH=src`. Step 2 avoids all of that.
> The committed `.vscode/` settings also put `src/` on the path for VS Code
> terminals and provide an F5 launch config ("RijalMap server").

## Run

From the repository root, venv active:

```
python -m uvicorn rijalmap.api:app --reload
```

Open http://127.0.0.1:8000

Command line version: `python -m rijalmap.cli "Sahih al-Bukhari" 1`

## API

| Endpoint | What it returns |
| --- | --- |
| `GET /api/sources` | books in the database |
| `GET /api/graph/{source}/{hadith_no}` | merged graph for a book + number |
| `GET /api/graph/entry/{entry_id}` | graph for one dataset row |
| `GET /api/search?q=...` | hadith text search (English/Arabic) |
| `GET /api/narrators/search?q=...` | narrator search by name, with dates and teacher/student/chain counts |
| `GET /api/narrator/{id}` | one narrator: entry, teachers, students, chain appearances |
| `GET /api/narrator/{id}/relations?kind=teachers\|students&q=...&limit=...&offset=...` | full teacher/student list, filterable and paged |
| `GET /api/relation?teacher_id=...&student_id=...` | student–teacher lookup for one pair |

## Diagnostics

`python -m rijalmap.diagnostics stats | contradicted | alignment | numbers | duplicates <hadith.csv>`

## Tests

Use a throwaway database; the tests DROP and recreate tables.

```
set TEST_DATABASE_URL=postgresql+psycopg2://postgres:PASSWORD@localhost:5432/rijalmap_test
python -m pytest -q
```

## Known limits

- Only ~1.6% of narrators have a birth date, so red links are rare by nature; amber means "not recorded", not "wrong".
- Some hadith numbers in the dataset do not match printed books (flagged in the page). Text search opens the exact row.
- Chains can have missing narrators or same-name mix-ups in the dataset; red/amber links expose these.
