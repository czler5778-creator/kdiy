# -*- coding: utf-8 -*-
"""CKB v1 建库（W-25a/b）＋能力图谱（W-36）。

数据源：现役层根的 library、card-semantics、rulings-unified、ckb-ruling-bindings、
weather_cards(27 wx)、组合 spec/验证工件。产物：artifacts/kb/ckb-v1.sqlite3、
ckb-v1.jsonl、ckb-coverage-v1.json。路径由 `tools/provenance/layout.py` 派生
（有现役激活指针时指向该 generation），不再写死 v219。
"""
import hashlib
import json
import pathlib
import re
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "tools" / "provenance"))
import layout as _layout  # noqa: E402

OUT = _layout.ckb_dir()
DB = _layout.ckb_path()
JSONL = OUT / "ckb-v1.jsonl"
COVERAGE = _layout.ckb_coverage_path()
COMBO_SPEC = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "combo-bie4-otk-spec.json"
COMBO_EVID = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "combo-verified-bie4_otk-219.json"


def _rel(path):
    return pathlib.Path(path).relative_to(_layout.ROOT).as_posix()


def _sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _clause_rows():
    sem = _layout.semantics_dir()
    sha = (sem / "LATEST").read_text(encoding="utf-8").strip()
    rows = [json.loads(line) for line in
            (sem / f"clauses-{sha}.jsonl").read_text(encoding="utf-8").splitlines()]
    return sha, {row["card_id"]: row for row in rows}


def _weather_rows():
    import weather_cards
    return weather_cards.all_weather_cards()


def _rulings():
    led = json.loads(_layout.rulings_path().read_text(encoding="utf-8"))
    bind = json.loads((ROOT / "data" / "rules" / "ckb-ruling-bindings.json").read_text(encoding="utf-8"))
    return led["rulings"], bind["bindings"]


def _template(text, card_type=None):
    import effect_lang
    try:
        plan = effect_lang.compile_effect(text or "", card_type)
        return plan.get("name") if plan else None
    except Exception:
        return None


TRIGGERS = (
    ("deployment", ("部署", "Deployment")),
    ("deathrattle", ("亡计", "Deathrattle", "Destruction")),
    ("attacked", ("被攻击", "is attacked", "being attacked")),
    ("attack", ("攻击", "attacks", "Attack")),
    ("turn_start", ("回合开始", "at the start of your turn", "at the start")),
    ("turn_end", ("回合结束", "at the end of", "end of your turn")),
    ("play_order", ("使用", "打出", "指令", "play a", "order")),
    ("destroyed", ("被消灭", "消灭", "destroyed")),
    ("deploy_other", ("部署单位时", "deploy a unit", "deploys a unit")),
    ("draw", ("抽牌", "抽 1", "抽1", "draw a card", "Draw a card")),
    ("move", ("移动", "移至", "move")),
    ("veteran", ("老兵", "Veteran", "becomes Veteran", "Becomes Veteran")),
)
TARGETS = (
    ("enemy_hq", ("敌方总部", "enemy HQ", "enemy headquarters")),
    ("enemy_unit", ("敌方单位", "enemy unit", "target enemy")),
    ("friendly_unit", ("友方单位", "friendly unit", "friendly units")),
    ("self", ("本单位", "自身", "this unit", "This unit")),
    ("adjacent", ("相邻", "adjacent")),
    ("all_units", ("所有单位", "所有友方", "所有敌方", "all units", "all friendly", "all enemy")),
    ("hand", ("手牌", "your hand", "to your hand")),
    ("deck", ("卡组", "deck")),
    ("support", ("支援阵线", "support line", "support")),
    ("frontline", ("前线", "frontline")),
)
ROLES = (
    ("damage", ("伤害", "造成", "damage", "Damage")),
    ("destroy", ("消灭", "摧毁", "destroy", "Destroy")),
    ("draw", ("抽牌", "抽 1", "抽1", "抽 2", "draw", "Draw")),
    ("buff", ("+1+1", "+2+2", "+3+3", "攻击力", "防御力", "+X", "gets +", "gains +")),
    ("summon", ("加入", "召唤", "add", "Add", "summon", "Summon")),
    ("retreat", ("撤退", "返回手中", "Retreat", "return it to hand")),
    ("cost", ("花费", "费用", "减费", "cost", "kredits", "Kredits")),
    ("resource", ("指挥点", "补给", "kredit slot", "kredits")),
    ("suppress", ("压制", "抑制", "Suppressed", "suppress")),
    ("keyword", ("闪击", "伏击", "冲击", "重甲", "动员", "老兵", "Blitz", "Ambush", "Shock", "Heavy Armor", "Mobilize", "Veteran")),
)


def _atoms(text, label, keywords, effects, axes):
    t = text or ""
    trigger = next((name for name, needles in TRIGGERS
                    if any(n in t for n in needles)), None)
    target = next((name for name, needles in TARGETS
                   if any(n in t for n in needles)), None)
    role = next((name for name, needles in ROLES
                 if any(n in t for n in needles)), None)
    numbers = [int(x) for x in re.findall(r"\d+", t)]
    duration = None
    if "本回合" in t or "直到回合结束" in t:
        duration = "turn"
    elif "永久" in t or "升级" in t:
        duration = "permanent"
    condition = None
    if any(k in t for k in ("若", "如果", "当", "除非", "时")):
        condition = "conditional"
    choice_random = None
    if "随机" in t:
        choice_random = "random"
    elif "选择" in t:
        choice_random = "choice"
    has_semantic = any((trigger, target, role, numbers, duration, condition, choice_random))
    return {"trigger": trigger, "target": target, "role": role,
            "amount": numbers[0] if numbers else None,
            "duration": duration, "condition": condition,
            "choice_random": choice_random, "has_semantic": has_semantic}


SCHEMA = """
CREATE TABLE cards(card_id TEXT PRIMARY KEY, name_en TEXT, name_zh TEXT, type TEXT,
  nation TEXT, rarity TEXT, cost INTEGER, attack INTEGER, defense INTEGER,
  text_en TEXT, text_zh TEXT, has_effect INTEGER, source_kind TEXT, version INTEGER);
CREATE TABLE clauses(card_id TEXT, lang TEXT, idx INTEGER, text TEXT, label TEXT,
  keywords TEXT, effects TEXT, axes TEXT, source_sha TEXT,
  PRIMARY KEY(card_id, lang, idx));
CREATE TABLE relations(card_id TEXT, kind TEXT, target TEXT);
CREATE TABLE implementations(card_id TEXT PRIMARY KEY, template TEXT);
CREATE TABLE evidence(kind TEXT, path TEXT, sha256 TEXT, grade TEXT);
CREATE TABLE owner_reports(report_id TEXT PRIMARY KEY, date TEXT, condition TEXT, statement TEXT, original_answer TEXT, status TEXT, scope_note TEXT, mechanisms TEXT);
CREATE TABLE owner_rulings(ruling_id TEXT PRIMARY KEY, topic TEXT, quote TEXT,
  effect TEXT, date TEXT, source TEXT);
CREATE TABLE card_ruling(card_id TEXT, ruling_id TEXT, scope_kind TEXT);
CREATE TABLE features(card_id TEXT, lang TEXT, idx INTEGER, trigger TEXT, target TEXT,
  role TEXT, amount INTEGER, duration TEXT, condition TEXT, choice_random TEXT,
  has_semantic INTEGER, source_sha TEXT);
CREATE TABLE card_roles(card_id TEXT, role TEXT, hits INTEGER, source TEXT);
CREATE TABLE combos(combo_id TEXT PRIMARY KEY, name TEXT, version INTEGER,
  capability_level TEXT, evidence_grade TEXT, verified INTEGER, source_json TEXT);
CREATE TABLE combo_cards(combo_id TEXT, card_id TEXT, count INTEGER, role TEXT);
CREATE TABLE failure_modes(combo_id TEXT, mode TEXT);
CREATE TABLE combo_evidence(combo_id TEXT, kind TEXT, path TEXT, sha256 TEXT, verified INTEGER);
CREATE TABLE synergy_edges(card_id TEXT, other_id TEXT, relation TEXT, basis TEXT);
CREATE TABLE counter_edges(combo_id TEXT, counter TEXT, basis TEXT);
CREATE TABLE stale(item_type TEXT, item_id TEXT, reason TEXT, detected_version INTEGER);
CREATE VIRTUAL TABLE fts_cards USING fts5(card_id UNINDEXED, name_en, name_zh, text_en, text_zh, clause_text);
"""


def build():
    lib = json.loads(_layout.library_path().read_text(encoding="utf-8"))
    sem_sha, sem = _clause_rows()
    rulings, bindings = _rulings()
    weather = _weather_rows()
    OUT.mkdir(parents=True, exist_ok=True)
    if DB.exists():
        DB.unlink()
    db = sqlite3.connect(DB)
    db.executescript(SCHEMA)
    cards = {}
    for cid, card in lib["cards"].items():
        text = card.get("text") or {}
        row = sem.get(cid) or {}
        cards[cid] = {
            "card_id": cid,
            "name_en": (card.get("name") or {}).get("en-EN"),
            "name_zh": (card.get("name") or {}).get("zh-Hans"),
            "type": card.get("type"), "nation": card.get("nation"),
            "rarity": card.get("rarity"),
            "cost": row.get("kredits") if row.get("kredits") is not None else None,
            "attack": row.get("attack"), "defense": row.get("defense"),
            "text_en": text.get("en-EN"), "text_zh": text.get("zh-Hans"),
            "has_effect": 1 if (text.get("en-EN") or "").strip() else 0,
            "source_kind": "library", "version": lib.get("game_version"),
        }
    for row in weather:
        cid = row["id"]
        cards[cid] = {
            "card_id": cid, "name_en": row.get("name_en"), "name_zh": row.get("name"),
            "type": row.get("type"), "nation": row.get("faction"), "rarity": "derived",
            "cost": row.get("cost"), "attack": None, "defense": None,
            "text_en": row.get("effect"), "text_zh": row.get("effect"),
            "has_effect": 1, "source_kind": "weather_variant", "version": lib.get("game_version"),
        }
    clause_count = feature_count = semantic_count = 0
    role_hits = {}
    for cid in sorted(cards):
        row = sem.get(cid)
        clauses = []
        if row:
            for lang, key in (("en", "clauses"), ("zh", "clauses_zh")):
                for idx, clause in enumerate(row.get(key) or []):
                    clauses.append((cid, lang, idx, clause.get("text"),
                                    clause.get("label"),
                                    json.dumps(clause.get("keywords") or [], ensure_ascii=False),
                                    json.dumps(clause.get("effects") or [], ensure_ascii=False),
                                    json.dumps(clause.get("axes") or [], ensure_ascii=False),
                                    sem_sha))
        else:
            clauses.append((cid, "en", 0, cards[cid]["text_en"], "weather_variant",
                            "[]", "[]", "[]", "weather_cards"))
        db.executemany("INSERT INTO clauses VALUES (?,?,?,?,?,?,?,?,?)", clauses)
        clause_count += len(clauses)
        db.execute("INSERT INTO cards VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   tuple(cards[cid][k] for k in
                         ("card_id", "name_en", "name_zh", "type", "nation", "rarity",
                          "cost", "attack", "defense", "text_en", "text_zh",
                          "has_effect", "source_kind", "version")))
        template = _template(cards[cid]["text_zh"] or cards[cid]["text_en"], cards[cid]["type"])
        db.execute("INSERT INTO implementations VALUES (?,?)", (cid, template))
        clause_text = " ".join(str(c[3] or "") for c in clauses)
        db.execute("INSERT INTO fts_cards VALUES (?,?,?,?,?,?)",
                   (cid, cards[cid]["name_en"], cards[cid]["name_zh"],
                    cards[cid]["text_en"], cards[cid]["text_zh"], clause_text))
        for c in clauses:
            atoms = _atoms(c[3], c[4], json.loads(c[5]), json.loads(c[6]), json.loads(c[7]))
            db.execute("INSERT INTO features VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (cid, c[1], c[2], atoms["trigger"], atoms["target"], atoms["role"],
                        atoms["amount"], atoms["duration"], atoms["condition"],
                        atoms["choice_random"], 1 if atoms["has_semantic"] else 0, c[8]))
            feature_count += 1
            if atoms["has_semantic"]:
                semantic_count += 1
            if atoms["role"]:
                role_hits.setdefault(cid, {}).setdefault(atoms["role"], 0)
                role_hits[cid][atoms["role"]] += 1
    for cid, roles in sorted(role_hits.items()):
        for role, hits in sorted(roles.items()):
            db.execute("INSERT INTO card_roles VALUES (?,?,?,?)", (cid, role, hits, "features"))
    for rel in lib.get("relations") or []:
        db.execute("INSERT INTO relations VALUES (?,?,?)",
                   (rel.get("card_id"), rel.get("kind"), rel.get("target")))
    for ruling in rulings:
        db.execute("INSERT INTO owner_rulings VALUES (?,?,?,?,?,?)",
                   (ruling.get("id"), ruling.get("topic"), ruling.get("quote"),
                    ruling.get("effect"), ruling.get("date"), ruling.get("source")))
    for binding in bindings:
        for cid in binding.get("card_ids") or []:
            if cid in cards:
                db.execute("INSERT INTO card_ruling VALUES (?,?,?)",
                           (cid, binding.get("ruling_id"), binding.get("scope_kind")))
    evidence = [
        ("official", _rel(_layout.library_path()), _sha(_layout.library_path()), "A"),
        ("official", _rel(_layout.semantics_dir()), sem_sha, "A"),
        ("official", "data/rules/rulings-unified.json",
         _sha(_layout.rulings_path()), "A"),
        ("official", "data/rules/ckb-ruling-bindings.json",
         _sha(ROOT / "data/rules/ckb-ruling-bindings.json"), "A"),
        ("derived", "tools/sim/weather_cards.py",
         _sha(ROOT / "tools/sim/weather_cards.py"), "B"),
    ]
    for kind, rel, sha, grade in evidence:
        db.execute("INSERT INTO evidence VALUES (?,?,?,?)", (kind, rel, sha, grade))
    combo_count = 0
    combo_specs = sorted((ROOT / "artifacts" / "sim" / "full-pool-20261016").glob("combo-*-spec.json"))
    combo_edges = {
        "bie4_otk": [("beriev_be4", "no_retreat", "protected_by", "避免被自身触发撤退"),
                     ("beriev_be4", "kanazawa_regiment", "leave_payoff", "非消灭离场→敌方总部 2 伤害")],
        "aura_summon": [("m8_greyhound", "654th_rifles", "aura_buff", "光环使召唤物落地 +1 攻击")],
    }
    for spec_path in combo_specs:
        if not spec_path.exists():
            continue
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        verified_path = spec_path.with_name("combo-verified-%s-%s.json"
                                           % (spec["combo_id"], spec["version"]))
        if not verified_path.exists():
            continue
        verified = json.loads(verified_path.read_text(encoding="utf-8"))
        db.execute("INSERT OR REPLACE INTO combos VALUES (?,?,?,?,?,?,?)",
                   (spec["combo_id"], spec["name"], spec["version"],
                    spec["capability_level"], spec["evidence_grade"],
                    1 if verified.get("verified") else 0, str(spec_path.relative_to(ROOT))))
        for card in spec["cards"]:
            db.execute("INSERT INTO combo_cards VALUES (?,?,?,?)",
                       (spec["combo_id"], card["card_id"], card["count"], card.get("role")))
        for mode in spec["failure_modes"]:
            db.execute("INSERT INTO failure_modes VALUES (?,?)", (spec["combo_id"], mode))
        db.execute("INSERT INTO combo_evidence VALUES (?,?,?,?,?)",
                   (spec["combo_id"], "combo_verified", str(verified_path.relative_to(ROOT)),
                    _sha(verified_path), 1 if verified.get("verified") else 0))
        for edge in combo_edges.get(spec["combo_id"], []):
            db.execute("INSERT INTO synergy_edges VALUES (?,?,?,?)", edge)
        for mode in spec["failure_modes"]:
            db.execute("INSERT INTO counter_edges VALUES (?,?,?)",
                       (spec["combo_id"], mode, "spec.failure_modes"))
        combo_count += 1
    import json as _json
    reports_path = ROOT / 'data' / 'mechanics' / 'player-reports.json'
    if reports_path.exists():
        reports = _json.loads(reports_path.read_text(encoding='utf-8')).get('reports') or []
        for report in reports:
            db.execute('INSERT INTO owner_reports VALUES (?,?,?,?,?,?,?,?)', (
                report.get('id'), report.get('date'), report.get('condition'),
                report.get('statement'), report.get('original_answer'), report.get('status'),
                report.get('scope_note'), _json.dumps(report.get('mechanisms') or [], ensure_ascii=False)))
    db.commit()
    counts = {
        "cards": db.execute("SELECT count(*) FROM cards").fetchone()[0],
        "cards_library": db.execute("SELECT count(*) FROM cards WHERE source_kind='library'").fetchone()[0],
        "cards_weather": db.execute("SELECT count(*) FROM cards WHERE source_kind='weather_variant'").fetchone()[0],
        "clauses": db.execute("SELECT count(*) FROM clauses").fetchone()[0],
        "relations": db.execute("SELECT count(*) FROM relations").fetchone()[0],
        "rulings": db.execute("SELECT count(*) FROM owner_rulings").fetchone()[0],
        "card_ruling": db.execute("SELECT count(*) FROM card_ruling").fetchone()[0],
        "with_template": db.execute("SELECT count(*) FROM implementations WHERE template IS NOT NULL").fetchone()[0],
        "with_clauses": db.execute("SELECT count(DISTINCT card_id) FROM clauses").fetchone()[0],
        "with_ruling": db.execute("SELECT count(DISTINCT card_id) FROM card_ruling").fetchone()[0],
        "features": feature_count,
        "features_semantic": semantic_count,
        "cards_with_roles": db.execute("SELECT count(DISTINCT card_id) FROM card_roles").fetchone()[0],
        "combos": combo_count,
        "synergy_edges": db.execute("SELECT count(*) FROM synergy_edges").fetchone()[0],
        "counter_edges": db.execute("SELECT count(*) FROM counter_edges").fetchone()[0],
    }
    with JSONL.open("w", encoding="utf-8") as fh:
        for cid in sorted(cards):
            row = db.execute("SELECT * FROM cards WHERE card_id=?", (cid,)).fetchone()
            cols = [d[0] for d in db.execute("SELECT * FROM cards LIMIT 0").description]
            item = dict(zip(cols, row))
            item["clauses"] = [
                {"lang": lang, "idx": idx, "text": text, "label": label}
                for lang, idx, text, label in db.execute(
                    "SELECT lang, idx, text, label FROM clauses WHERE card_id=? ORDER BY lang, idx",
                    (cid,))]
            item["relations"] = [
                {"kind": kind, "target": target}
                for kind, target in db.execute(
                    "SELECT kind, target FROM relations WHERE card_id=?", (cid,))]
            item["template"] = (db.execute(
                "SELECT template FROM implementations WHERE card_id=?", (cid,)).fetchone() or [None])[0]
            item["rulings"] = [r[0] for r in db.execute(
                "SELECT ruling_id FROM card_ruling WHERE card_id=?", (cid,))]
            item["roles"] = [r[0] for r in db.execute(
                "SELECT role FROM card_roles WHERE card_id=?", (cid,))]
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    db.close()
    coverage = {
        "schema": 1, "task": "ckb", "version": lib.get("game_version"),
        "library_version": lib.get("library_version"), "semantics_sha": sem_sha,
        "counts": counts,
        "targets": {"cards": 1673, "clauses": 3923, "relations": 391},
        "coverage": {
            "cards_with_clauses": counts["with_clauses"] / counts["cards"],
            "cards_with_template": counts["with_template"] / counts["cards"],
            "cards_with_ruling": counts["with_ruling"] / counts["cards"],
            "cards_with_roles": counts["cards_with_roles"] / counts["cards"],
            "clauses_with_semantic_atom": (semantic_count / clause_count) if clause_count else 0,
        },
        "db_sha256": _sha(DB), "jsonl_sha256": _sha(JSONL),
        "notes": ["wx 变体 27 张来自 tools/sim/weather_cards.py（派生卡，不在官方卡池）",
                  "features 为启发式原子抽取（C 级推断），每条带 source_sha；role 来自 features",
                  "combo bie4_otk 从 spec/verified 工件导入（L3/B）"],
        "officially_verified": False,
    }
    COVERAGE.write_text(json.dumps(coverage, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # ITEM-0097-CKB-SINGLE-SOURCE：重建后立即刷新来源元数据，避免 ckb-meta 陈旧
    try:
        sys.path.insert(0, str(ROOT / 'tools' / 'kb'))
        import ckb_meta
        ckb_meta.main(['--write'])
    except Exception as error:                                   # noqa: BLE001
        print('warning: ckb-meta 刷新失败：%s: %s' % (type(error).__name__, error))
    return coverage


if __name__ == "__main__":
    cov = build()
    print("cards:", cov["counts"]["cards"], "| clauses:", cov["counts"]["clauses"],
          "| features:", cov["counts"]["features"], "| semantic:", cov["counts"]["features_semantic"],
          "| roles:", cov["counts"]["cards_with_roles"], "| combos:", cov["counts"]["combos"])
    print("coverage:", cov["coverage"])
