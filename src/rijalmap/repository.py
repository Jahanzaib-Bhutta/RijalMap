"""The only module that talks to PostgreSQL."""
from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Engine

from rijalmap.config import database_url
from rijalmap.models import Narrator

# number_suspect: the dataset's own hadith_id is shared with other rows AND differs from the hadith number.
# In the files checked so far (Bukhari 1835, 1900) such rows carry a hadith number that does not match
# sunnah.com, although the text and chain in the row agree with each other.
ENTRY_SELECT = """
SELECT e.entry_id, e.source, e.hadith_no, e.chapter, e.text_ar, e.text_en,
       (e.dataset_hadith_id IS NOT NULL
        AND e.hadith_no <> e.dataset_hadith_id::text
        AND EXISTS (SELECT 1 FROM hadith_entries x
                    WHERE x.dataset_hadith_id = e.dataset_hadith_id AND x.entry_id <> e.entry_id)) AS number_suspect
FROM hadith_entries e
"""

SEARCH_SQL = """
SELECT e.entry_id, e.source, e.hadith_no, LEFT(e.text_en, 240) AS snippet,
       ts_rank(to_tsvector('english', coalesce(e.text_en, '')), plainto_tsquery('english', :q)) AS rank
FROM hadith_entries e
WHERE (to_tsvector('english', coalesce(e.text_en, '')) @@ plainto_tsquery('english', :q)
       OR to_tsvector('simple', coalesce(e.text_ar, '')) @@ plainto_tsquery('simple', :q))
  AND (CAST(:source AS TEXT) IS NULL OR e.source = :source)
ORDER BY rank DESC, e.entry_id
LIMIT :limit
"""


class Repository:
    def __init__(self, engine: Engine | None = None):
        self.engine = engine or create_engine(database_url())

    def list_sources(self) -> list[str]:
        with self.engine.connect() as conn:
            rows = conn.execute(text("SELECT DISTINCT source FROM hadith_entries ORDER BY source"))
            return [r[0] for r in rows]

    def get_entries(self, source: str, hadith_no: str) -> list[dict]:
        sql = text(ENTRY_SELECT + " WHERE e.source = :source AND e.hadith_no = :no ORDER BY e.entry_id")
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(sql, {"source": source, "no": str(hadith_no).strip()}).mappings()]

    def get_entry(self, entry_id: int) -> dict | None:
        with self.engine.connect() as conn:
            row = conn.execute(text(ENTRY_SELECT + " WHERE e.entry_id = :id"), {"id": entry_id}).mappings().first()
            return dict(row) if row else None

    def search_text(self, query: str, source: str | None = None, limit: int = 15) -> list[dict]:
        """Full-text search over the English and Arabic hadith text. Finds a hadith whatever its number says."""
        with self.engine.connect() as conn:
            rows = conn.execute(text(SEARCH_SQL), {"q": query, "source": source, "limit": limit}).mappings()
            return [{k: v for k, v in r.items() if k != "rank"} for r in rows]

    def get_chains(self, entry_ids: list[int]) -> dict[int, list[int]]:
        """entry_id -> narrator ids in stored order (nearest the collector first, Companion last)."""
        chains: dict[int, list[int]] = {e: [] for e in entry_ids}
        if not entry_ids:
            return chains
        sql = text("""SELECT entry_id, narrator_id FROM chain_members
                      WHERE entry_id IN :ids ORDER BY entry_id, position""").bindparams(
            bindparam("ids", expanding=True))
        with self.engine.connect() as conn:
            for entry_id, narrator_id in conn.execute(sql, {"ids": list(entry_ids)}):
                chains[entry_id].append(narrator_id)
        return chains

    def get_narrators(self, ids) -> dict[int, Narrator]:
        ids = list(set(ids))
        if not ids:
            return {}
        sql = text("""SELECT narrator_id, name, grade, birth_year_ah, death_year_ah, birth_text, death_text
                      FROM narrators WHERE narrator_id IN :ids""").bindparams(bindparam("ids", expanding=True))
        with self.engine.connect() as conn:
            return {r["narrator_id"]: Narrator(**r) for r in conn.execute(sql, {"ids": ids}).mappings()}

    def recorded_pairs(self, ids) -> set[tuple[int, int]]:
        """All (teacher_id, student_id) pairs recorded in the dictionary among the given narrator ids."""
        ids = list(set(ids))
        if not ids:
            return set()
        sql = text("""SELECT teacher_id, student_id FROM narrator_relations
                      WHERE teacher_id IN :ids AND student_id IN :ids""").bindparams(
            bindparam("ids", expanding=True))
        with self.engine.connect() as conn:
            return {(t, s) for t, s in conn.execute(sql, {"ids": ids})}

    def is_recorded(self, teacher_id: int, student_id: int) -> bool:
        return (teacher_id, student_id) in self.recorded_pairs([teacher_id, student_id])

    # ----- individual narrator search and student-teacher lookup -----

    @staticmethod
    def _like_pattern(token: str) -> str:
        """A '%token%' LIKE pattern with the token's own % / _ / \\ escaped."""
        escaped = token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return f"%{escaped}%"

    def search_narrators(self, query: str, limit: int = 20) -> list[dict]:
        """Find narrators by name (Latin or Arabic, every word must match).

        Each result carries the dates/grade and teacher/student/chain counts, because
        many narrators share a name and the counts are what tell them apart.
        Names that START with the query rank first, then the most frequent in chains.
        """
        tokens = query.split()
        if not tokens:
            return []
        conditions = " AND ".join(
            f"lower(n.name) LIKE lower(:tok{i}) ESCAPE '\\'" for i in range(len(tokens)))
        params = {f"tok{i}": self._like_pattern(t) for i, t in enumerate(tokens)}
        params["prefix"] = self._like_pattern(query.strip())[1:]  # 'query%' without the leading %
        params["lim"] = limit
        sql = text(f"""
            SELECT n.narrator_id, n.name, n.grade, n.birth_year_ah, n.death_year_ah,
                   n.birth_text, n.death_text,
                   (SELECT COUNT(*) FROM narrator_relations r WHERE r.student_id = n.narrator_id)
                       AS teachers_total,
                   (SELECT COUNT(*) FROM narrator_relations r WHERE r.teacher_id = n.narrator_id)
                       AS students_total,
                   (SELECT COUNT(*) FROM chain_members c WHERE c.narrator_id = n.narrator_id)
                       AS chain_appearances
            FROM narrators n
            WHERE {conditions}
            ORDER BY CASE WHEN lower(n.name) LIKE lower(:prefix) ESCAPE '\\' THEN 0 ELSE 1 END,
                     chain_appearances DESC, length(n.name), n.name
            LIMIT :lim""")
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).mappings()]

    def get_relations(self, narrator_id: int, limit: int = 25, offset: int = 0,
                      query: str | None = None) -> dict:
        """A narrator's recorded teachers and students, with the total count of each.

        `query` filters both lists by name; `total` is then the matching count.
        """
        return {kind: self.get_relation_list(narrator_id, kind, limit, offset, query)
                for kind in ("teachers", "students")}

    def get_relation_list(self, narrator_id: int, kind: str, limit: int = 25, offset: int = 0,
                          query: str | None = None) -> dict:
        """One side of a narrator's relations: kind is 'teachers' or 'students'."""
        if kind not in ("teachers", "students"):
            raise ValueError(f"kind must be 'teachers' or 'students', not {kind!r}")
        other, own = (("teacher_id", "student_id") if kind == "teachers"
                      else ("student_id", "teacher_id"))
        where = f"r.{own} = :id"
        params: dict = {"id": narrator_id, "lim": limit, "off": offset}
        if query and query.strip():
            where += " AND lower(n.name) LIKE lower(:q) ESCAPE '\\'"
            params["q"] = self._like_pattern(query.strip())
        with self.engine.connect() as conn:
            total = conn.execute(text(f"""SELECT COUNT(*) FROM narrator_relations r
                                          JOIN narrators n ON n.narrator_id = r.{other}
                                          WHERE {where}"""), params).scalar()
            rows = conn.execute(text(f"""SELECT n.narrator_id, n.name, n.grade,
                                                n.birth_year_ah, n.death_year_ah,
                                                n.birth_text, n.death_text
                                         FROM narrator_relations r
                                         JOIN narrators n ON n.narrator_id = r.{other}
                                         WHERE {where} ORDER BY n.name LIMIT :lim OFFSET :off"""),
                                params).mappings()
            return {"total": total, "limit": limit, "offset": offset,
                    "items": [dict(r) for r in rows]}

    def narrator_entries(self, narrator_id: int, limit: int = 10, offset: int = 0) -> dict:
        """Hadith entries whose chain contains this narrator (a sample, newest data first by entry)."""
        with self.engine.connect() as conn:
            total = conn.execute(text("SELECT COUNT(*) FROM chain_members WHERE narrator_id = :id"),
                                 {"id": narrator_id}).scalar()
            rows = conn.execute(text("""
                SELECT e.entry_id, e.source, e.hadith_no, c.position,
                       substr(coalesce(e.text_en, ''), 1, 200) AS snippet
                FROM chain_members c
                JOIN hadith_entries e ON e.entry_id = c.entry_id
                WHERE c.narrator_id = :id
                ORDER BY e.entry_id, c.position
                LIMIT :lim OFFSET :off"""),
                {"id": narrator_id, "lim": limit, "off": offset}).mappings()
            return {"total": total, "limit": limit, "offset": offset,
                    "items": [dict(r) for r in rows]}

    def relation_evidence(self, teacher_id: int, student_id: int, limit: int = 10) -> dict:
        """What the data records about ONE teacher -> student pair.

        `recorded` / `reverse_recorded`: the dictionary lists the pair (either direction).
        `chains_together`: chains where the two sit next to each other in that order,
        with a sample of those entries. Absence of a record is not proof against the link.
        """
        with self.engine.connect() as conn:
            recorded = conn.execute(text("""SELECT COUNT(*) FROM narrator_relations
                                            WHERE teacher_id = :t AND student_id = :s"""),
                                    {"t": teacher_id, "s": student_id}).scalar() > 0
            reverse = conn.execute(text("""SELECT COUNT(*) FROM narrator_relations
                                           WHERE teacher_id = :s AND student_id = :t"""),
                                   {"t": teacher_id, "s": student_id}).scalar() > 0
            # stored order is nearest-collector first, so the teacher sits one position
            # AFTER the student in chain_members.
            together = conn.execute(text("""
                SELECT COUNT(DISTINCT s.entry_id)
                FROM chain_members s
                JOIN chain_members t ON t.entry_id = s.entry_id AND t.position = s.position + 1
                WHERE s.narrator_id = :s AND t.narrator_id = :t"""),
                {"t": teacher_id, "s": student_id}).scalar()
            rows = conn.execute(text("""
                SELECT DISTINCT e.entry_id, e.source, e.hadith_no
                FROM chain_members s
                JOIN chain_members t ON t.entry_id = s.entry_id AND t.position = s.position + 1
                JOIN hadith_entries e ON e.entry_id = s.entry_id
                WHERE s.narrator_id = :s AND t.narrator_id = :t
                ORDER BY e.entry_id
                LIMIT :lim"""),
                {"t": teacher_id, "s": student_id, "lim": limit}).mappings()
            return {"recorded": recorded, "reverse_recorded": reverse,
                    "chains_together": together, "entries": [dict(r) for r in rows]}
