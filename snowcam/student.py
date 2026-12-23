"""Student reader (shadow mode, 2026-11-27): a frozen image model (CLIP or DINOv2) plus small per-field
layers trained on our own labelled frames (labels: Sonnet checks, else confident first reads).

v3 (11-27): snow cover and snowmaking read DINOv2-small features, the other fields CLIP B/32;
snow cover is trained on Sonnet labels only. Lab, random Sonnet checks on cams it has seen, two
test splits: snow cover 97% and 93% (CLIP-only v1: 78% and 78%; Haiku on the same frames: 53%).

It runs on the runner's CPU beside the Haiku first read and logs its answers in student_preds;
`snowcam student-report` scores both against the same random Sonnet checks. It publishes
nothing until that report shows it holding up (lab test 11-27: on identical random-check frames
vs Sonnet it beat Haiku on snow cover 73% vs 53%, fresh snow 92% vs 80%, visibility 91% vs 84%).

Model file: models/student-<version>.npz (heads, per-cam mean embeddings, confidence thresholds),
written by lab/student_export.py.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "models" / "student-v5.npz"
# Frozen image model, stored in the model file as "open_clip:<name>:<pretrained>" or "timm:<name>".
DEFAULT_BACKBONE = "open_clip:ViT-B-32-quickgelu:openai"


def load_backbone(spec: str):
    """(encode, preprocess) for a backbone spec; lab/student_embed.py uses the same function so
    training and production embeddings match exactly."""
    kind, _, rest = spec.partition(":")
    if kind == "timm":
        import timm
        model = timm.create_model(rest, pretrained=True, num_classes=0, img_size=224)
        cfg = timm.data.resolve_data_config({}, model=model)
        cfg.update(input_size=(3, 224, 224), crop_pct=1.0)
        prep = timm.data.create_transform(**cfg)
        encode = model.forward
    elif kind == "open_clip":
        import open_clip
        name, _, pretrained = rest.partition(":")
        model, _, prep = open_clip.create_model_and_transforms(name, pretrained=pretrained)
        encode = model.encode_image
    else:
        raise ValueError(f"unknown backbone {spec!r}")
    model.eval()
    return encode, prep

# A class that needs more than its field's threshold before it counts as sure (12-16). v5 calls fog, low cloud and crisp
# grey views "snowing". Blind eyeball, API-off days, NWS chance of precipitation above 10%, clear calls only (right / wrong):
# at 0.70, 37 / 32 on 12-04..12-10 and 38 / 19 on 12-11..12-15; at 0.90, 34 / 19 and 31 / 6. The same eye agreed with the
# Sonnet checks on 43 of 45 clear calls. Below it the field stays unsure (no value), never flipped to "none".
# Crowds (12-17): "busy" is the page's headline and outranks every other base cam. Blind eyeball, API-off days, clear calls only
# (right / wrong): below 0.90 3 / 13 (the rest were an ordinary base), at 0.90+ 11 / 1. Below it: see BUSY_LEAN.
# Snow cover (12-20): "thin" is the page's headline too. v3 out of sample against Sonnet: at 0.70-0.90 "thin" was wrong on 76 of 177 checks
# ("good" at the same confidence on 34 of 362), at 0.90+ on 19 of 973. Live v5, blind eyeball, clear calls: 9 of 30 wrong under 0.90, 2 of 13
# at 0.90-0.95, 0 of 15 above; "good" at 0.70-0.90 0 of 20. Below it: see COVER_LEAN.
CLASS_FLOOR = {("precip_now", "snow"): 0.90, ("base_busyness", "busy"): 0.90, ("snow_cover", "thin"): 0.90}
COVER_LEAN = 0.7  # an unsure "thin" from here up (v5's line for a sure cover) is stored as a lean (conf 0): it never says thin, but it keeps its vote against "good"
BUSY_LEAN = 0.5  # an unsure "busy" from here up is stored as a lean (conf 0): another cam's "quiet" must not win against it

SCHEMA = """
create table if not exists student_preds (
  id integer primary key, reading_id integer unique, frame_id integer, cam text not null, ts text not null,
  version text not null, fields text not null, sure text not null
);
"""


class Student:
    def __init__(self, path: Path = MODEL):
        z = np.load(path, allow_pickle=True)
        self.version = str(z["version"])
        self.fields = [str(f) for f in z["fields"]]
        import torch
        self.torch = torch
        cams = [str(c) for c in z["cams"]]
        if "encoders" in z:  # v3+: one or more encoders, each field reads one of them
            n = len(z["encoders"])
            specs = [str(z[f"enc{i}_backbone"]) for i in range(n)]
            means = [(dict(zip(cams, z[f"enc{i}_cam_means"])), z[f"enc{i}_global_mean"]) for i in range(n)]
            enc_of = {f: int(z[f"{f}_encoder"]) for f in self.fields}
        else:  # v1/v2: a single encoder
            specs = [str(z["backbone"]) if "backbone" in z else DEFAULT_BACKBONE]
            means = [(dict(zip(cams, z["cam_means"])), z["global_mean"])]
            enc_of = {f: 0 for f in self.fields}
        self.backbones = specs
        self.encoders = [load_backbone(s) for s in specs]
        self.means = means
        self.heads = {f: (enc_of[f], z[f"{f}_coef"], z[f"{f}_intercept"], [str(c) for c in z[f"{f}_classes"]],
                          float(z[f"{f}_threshold"])) for f in self.fields}

    def embed(self, im) -> list[np.ndarray]:
        """One feature vector per encoder: the whole frame plus the max over its four tiles."""
        w, h = im.size
        tiles = [im.crop((x * w // 2, y * h // 2, (x + 1) * w // 2, (y + 1) * h // 2)) for y in (0, 1) for x in (0, 1)]
        out = []
        with self.torch.no_grad():
            for encode, prep in self.encoders:
                e = encode(self.torch.stack([prep(t) for t in [im] + tiles]))
                e = (e / e.norm(dim=-1, keepdim=True)).numpy().astype(np.float32)
                out.append(np.concatenate([e[0], e[1:].max(0)]))
        return out

    def _x(self, k: int, cam_id: str, embs: list[np.ndarray]) -> np.ndarray:
        cam_means, glob = self.means[k]
        return np.concatenate([embs[k], embs[k] - cam_means.get(cam_id, glob)])

    def predict(self, cam_id: str, embs: list[np.ndarray]) -> tuple[dict, dict]:
        out, sure = {}, {}
        for f, (k, coef, b, classes, thr) in self.heads.items():
            # v5: encoder -1 reads every encoder's features side by side
            x = np.concatenate([self._x(i, cam_id, embs) for i in range(len(embs))]) if k < 0 else self._x(k, cam_id, embs)
            z = coef @ x + b
            if len(classes) == 2:  # sklearn binary: one row, positive class is classes[1]
                p1 = 1 / (1 + np.exp(-z[0]))
                p = np.array([1 - p1, p1])
            else:
                p = np.exp(z - z.max())
                p = p / p.sum()
            i = int(p.argmax())
            out[f] = {"value": classes[i], "conf": round(float(p[i]), 3)}
            sure[f] = bool(p[i] >= max(thr, CLASS_FLOOR.get((f, classes[i]), 0)))
        return out, sure


    def read_path(self, cam_id: str, path) -> tuple[dict, dict, list]:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        if im.width > 640:  # trained on the 640 px archive copies
            im = im.resize((640, round(im.height * 640 / im.width)), Image.LANCZOS)
        embs = self.embed(im)
        fields, sure = self.predict(cam_id, embs)
        return fields, sure, embs


def log_pred(con, s: "Student", reading_id: int, frame_id: int, cam: str, ts: str, fields: dict, sure: dict,
             embs: list) -> None:
    """Log the student's answer for a reading and keep its embeddings for the archive."""
    con.executescript(SCHEMA)
    EMB_DIR.mkdir(parents=True, exist_ok=True)
    np.savez(EMB_DIR / f"{reading_id}.npz", backbones=np.array(s.backbones),
             **{f"enc{i}": e.astype(np.float16) for i, e in enumerate(embs)})
    con.execute("insert or ignore into student_preds(reading_id, frame_id, cam, ts, version, fields, sure) "
                "values (?,?,?,?,?,?,?)", (reading_id, frame_id, cam, ts, s.version, json.dumps(fields), json.dumps(sure)))


EMB_DIR = ROOT / "data" / "student-emb"  # this pass only (never committed); the archive packs them


def shadow(reg, con, since_iso: str) -> int:
    """Run the student on every daytime frame read since since_iso and log its answers. Each frame's
    embeddings are also saved for the archive, so retraining never has to re-embed frames."""
    from PIL import Image
    con.executescript(SCHEMA)
    rows = con.execute(
        "select r.id, r.frame_id, r.cam, r.ts, f.path, f.gates from readings r join frames f on f.id=r.frame_id "
        "where r.ts>=? and f.path is not null and r.id not in (select reading_id from student_preds)", (since_iso,)).fetchall()
    todo = []
    for r in rows:
        try:
            cam = reg.cam(r["cam"])
        except KeyError:
            continue
        sun = (json.loads(r["gates"] or "{}").get("metrics", {}) or {}).get("sun_elevation")
        if cam.role != "stake" and Path(r["path"]).exists() and (sun if sun is not None else -90) >= -6:
            todo.append(r)
    if not todo:
        print("student: nothing to read")
        return 0
    if not MODEL.exists():
        print(f"student: no model at {MODEL}")
        return 0
    s = Student()
    for r in todo:
        fields, sure, embs = s.read_path(r["cam"], r["path"])
        log_pred(con, s, r["id"], r["frame_id"], r["cam"], r["ts"], fields, sure, embs)
    con.commit()
    print(f"student {s.version}: read {len(todo)} frames in shadow mode")
    return len(todo)


SCALE = {
    "snow_cover": {"full": "good", "mostly": "good", "patchy": "thin", "bare": "thin"},
    "fresh_snow": {"none": "none", "dusting": "some", "light": "some", "heavy": "some"},
    "visibility": {"clear": "clear", "hazy": "hazy", "fog": "poor", "whiteout": "poor"},
    "snowmaking": {"on": "on", "off": "off"},
    "precip_now": {"none": "none", "snow": "snow", "rain_or_mix": "wet"},
}


def _lab(fields: dict | None, f: str):
    v = (fields or {}).get(f)
    if not isinstance(v, dict) or (v.get("conf") or 0) < 0.6:
        return None
    return SCALE[f].get(v.get("value"))


def report(con, days: int = 14) -> str:
    """Student vs Haiku first read, both against Sonnet checks on the same frames: the random
    checks (phase initial), then the snow-day checks from the forecast (phase storm)."""
    con.executescript(SCHEMA)
    lines = []
    for phase, what in (("initial", "random Sonnet checks"), ("storm", "snow-day (storm) Sonnet checks, random"),
                        ("storm-hard", "snow-day frames where the readers disagreed or the student was unsure")):
        rows = con.execute(
            "select p.fields sf, p.sure, r.fields ff, v.fields vf from student_preds p join readings r on r.id=p.reading_id "
            "join verifications v on v.reading_id=p.reading_id where v.phase=? and v.model like 'claude-sonnet%' "
            "and r.model not like 'student-%' and p.ts >= datetime('now', ?)", (phase, f"-{days} days")).fetchall()
        if not rows and phase != "initial":
            continue
        lines += [f"student vs Haiku against {what}, last {days} days ({len(rows)} checked frames)",
                  "field         student   Haiku    | student when sure (share) | snow cases: student / Haiku"]
        for f in SCALE:
            s_ok = h_ok = n = g_ok = g_n = pos = s_pos = h_pos = 0
            for r in rows:
                sv = json.loads(r["sf"]).get(f, {}).get("value")
                gold = _lab(json.loads(r["vf"]), f)
                hv = _lab(json.loads(r["ff"]), f)
                if gold is None or hv is None or sv is None:
                    continue
                n += 1
                s_ok += sv == gold
                h_ok += hv == gold
                if f in ("fresh_snow", "precip_now") and gold not in ("none",):
                    pos += 1; s_pos += sv == gold; h_pos += hv == gold
                if json.loads(r["sure"]).get(f):
                    g_n += 1
                    g_ok += sv == gold
            if n:
                snow = f"{s_pos}/{pos} / {h_pos}/{pos}" if f in ("fresh_snow", "precip_now") else ""
                lines.append(f"{f:12s}  {s_ok / n:6.0%}   {h_ok / n:6.0%}    | {g_ok}/{g_n} ({g_n / n:.0%})  n={n} | {snow}")
    allowed, why = solo_guard(con)
    lines.append(f"calm reads by the student alone (S0c): {'on' if allowed else 'OFF'}; {why}")
    return "\n".join(lines)


# --- Student reads alone at calm resorts (owner session 12-02, queue S0c) ---------------------------
# A trail or summit cam at a resort whose NWS forecast is known and not snowy is read by the student
# instead of Haiku when the student is sure on every field it reads. Those cams publish only student
# fields (fresh snow, cover, visibility, snowmaking, precipitation; lifts, busyness and lift lines come
# from base cams, which Haiku keeps reading). Random and spot checks sample student reads like any
# other, so the D49 bar still guards every published field. Rolled out on SOLO_SHARE of eligible
# frames; switched off automatically when student reads agree with the random checks 3+ points less
# than Haiku reads of the same cam roles over 7 days.
import os

SOLO_ROLES = {"trail", "summit"}
SOLO_SHARE = float(os.environ.get("SNOWCAM_STUDENT_SHARE", "1.0"))  # 12-02: 25%; 12-03: 100% (student-read 93.8% vs Haiku-read 90.6%), auto-off rule unchanged
SOLO_MODEL_PREFIX = "student-"
SOLO_GUARD_DAYS = 7
SOLO_GUARD_MIN = 40      # judged field checks on student reads before the guard can switch it off
SOLO_GUARD_DROP = 0.03   # 3 points below Haiku's agreement


def solo_pick(frame_id: int, share: float = SOLO_SHARE) -> bool:
    """Deterministic share of frames (spread evenly by frame id)."""
    return (frame_id * 2654435761 % 1000) < share * 1000


def solo_agreement(con, days: int = SOLO_GUARD_DAYS) -> dict:
    """Agreement of random (initial) and spot Sonnet checks with trail/summit first reads, by reader:
    {"student": (agree, n), "haiku": (agree, n)}, counted per judged field."""
    out = {"student": [0, 0], "haiku": [0, 0]}
    try:
        rows = con.execute(
            "select r.model, v.tiebreak from verifications v join readings r on r.id=v.reading_id "
            "where v.phase in ('initial','spot') and v.model like 'claude-sonnet%' and v.ts >= datetime('now', ?) "
            "and r.cam in (select cam from readings where model like 'student-%' "
            "              and ts >= datetime('now', ?) group by cam)",
            (f"-{days} days", f"-{days} days")).fetchall()
    except Exception:
        return {k: tuple(v) for k, v in out.items()}
    for model, tb in rows:
        k = "student" if (model or "").startswith(SOLO_MODEL_PREFIX) else "haiku" if "haiku" in (model or "") else None
        if k is None:
            continue
        for f, ok in (json.loads(tb or "{}").get("compare") or {}).items():
            if isinstance(ok, bool):
                out[k][0] += ok
                out[k][1] += 1
    return {k: tuple(v) for k, v in out.items()}


def solo_guard(con) -> tuple[bool, str]:
    """(allowed, why). Off when student reads trail Haiku reads of the same cams by 3+ points."""
    (sa, sn), (ha, hn) = (solo_agreement(con)[k] for k in ("student", "haiku"))
    if sn < SOLO_GUARD_MIN or not hn:
        return True, f"student reads checked {sn} fields in {SOLO_GUARD_DAYS} days (guard from {SOLO_GUARD_MIN})"
    s, h = sa / sn, ha / hn
    why = f"student-read agreement {s:.1%} ({sn}) vs Haiku-read {h:.1%} ({hn}), same cams, {SOLO_GUARD_DAYS} days"
    return (s >= h - SOLO_GUARD_DROP), why


_SOLO: list = []


def solo_reader():
    """The loaded Student, or None when the model file or its packages are missing (Haiku reads)."""
    if not _SOLO:
        s = None
        if MODEL.exists() and SOLO_SHARE > 0:
            try:
                s = Student()
            except Exception as e:  # missing torch/open_clip/timm or a bad file: Haiku reads everything
                print(f"student: not loaded for calm reads ({type(e).__name__}: {str(e)[:120]})")
        _SOLO.append(s)
    return _SOLO[0]


# The student predicts on the public scales (SCALE values), the readers on the finer prompt scales.
# A solo reading must use values the rest of the pipeline knows (12-02 13Z: the first five solo reads
# stored "thin"/"good" cover, which fusion's verdict did not recognise). Cover stays on its public
# grade (fusion and the check map both scales to it); a value with several reader equivalents
# (new snow "some", visibility "poor", precipitation "wet") cannot be stored, so Haiku reads that frame.
SOLO_VALUE = {
    "snow_cover": {"good": "good", "thin": "thin"},
    "fresh_snow": {"none": "none"},
    "visibility": {"clear": "clear", "hazy": "hazy"},
    "snowmaking": {"on": "on", "off": "off"},
    "precip_now": {"none": "none", "snow": "snow"},
}


def solo_fields(fields: dict, sure: dict) -> dict | None:
    """The reading to store when the student is sure on every field it reads and every value has
    one reader-scale equivalent, else None (Haiku reads the frame)."""
    fields = {f: v for f, v in (fields or {}).items() if f in SOLO_VALUE}  # v5 crowds stay with Haiku in solo reads
    if not fields or not all(sure.get(f) for f in fields):
        return None
    out = {}
    for f, v in fields.items():
        val = SOLO_VALUE.get(f, {}).get(v.get("value"))
        if val is None:
            return None
        out[f] = {"value": val, "conf": v["conf"]}
    return out


# --- Base cams at calm resorts (S0d step 2, 12-03) -------------------------------------------------
# The student has no head for base busyness, lift lines or lifts. At a calm resort a base cam is read by
# Haiku at most every BASE_HAIKU_EVERY_H hours; frames between are read by the student (snow fields, where
# the random checks show it matching or beating Haiku on base cams: cover 97/95, fresh 99/99, guns 98/96,
# precipitation 99/99, 11-19..12-03) and carry Haiku's base fields from that read. Lab 12-03 on 1856 checked
# calm base frames: busyness carried from a 1-3 h old Haiku read agrees with Sonnet as often as a fresh read
# (91.3% vs 91.3-91.8%). Carried values sit in the reading, so random and spot checks judge them on the new frame.
BASE_HAIKU_EVERY_H = float(os.environ.get("SNOWCAM_BASE_HAIKU_EVERY_H", "3.0"))


# API-off mode only: a representative reader value for student classes that span several reader values,
# so pages still say "new snow", "fog up top" or "rain or mix" while the student is the only reader.
FALLBACK_VALUE = {f: dict(v) for f, v in SOLO_VALUE.items()}
FALLBACK_VALUE["fresh_snow"]["some"] = "light"
FALLBACK_VALUE["visibility"]["poor"] = "fog"
FALLBACK_VALUE["precip_now"]["wet"] = "rain_or_mix"
FALLBACK_VALUE["base_busyness"] = {"quiet": "light", "normal": "normal", "busy": "busy"}


def fallback_fields(fields: dict, sure: dict) -> dict | None:
    """API-off mode: the student's sure fields only (any subset), in reader scales; None if none."""
    out = {}
    for f, v in (fields or {}).items():
        val = FALLBACK_VALUE.get(f, {}).get(v.get("value"))
        if sure.get(f) and val is not None:
            out[f] = {"value": val, "conf": v["conf"]}
    b = (fields or {}).get("base_busyness") or {}
    if b.get("value") == "busy" and not sure.get("base_busyness") and (b.get("conf") or 0) >= BUSY_LEAN:
        out["base_busyness"] = {"value": "busy", "conf": 0.0, "lean": b["conf"]}
    c = (fields or {}).get("snow_cover") or {}
    if c.get("value") == "thin" and not sure.get("snow_cover") and (c.get("conf") or 0) >= COVER_LEAN:
        out["snow_cover"] = {"value": "thin", "conf": 0.0, "lean": c["conf"]}
    # A gun's plume in front of the cam looks like fog (12-17: Boyne "fog" on 4 sunny frames with its guns on): say neither.
    if (out.get("visibility") or {}).get("value") == "fog" and (out.get("snowmaking") or {}).get("value") == "on":
        del out["visibility"]
    return out or None


def base_solo(fields: dict, sure: dict, haiku_fields: dict) -> tuple[dict | None, list]:
    """(reading, carried field names) for a base cam frame: the student's sure values on the fields a Haiku
    base read gives, plus the rest carried from that Haiku read; (None, []) when the student is unsure."""
    keep = {f: v for f, v in fields.items() if f in haiku_fields}
    out = solo_fields(keep, {f: sure.get(f) for f in keep})
    if out is None:
        return None, []
    carried = sorted(f for f in haiku_fields if f not in out)
    out.update({f: haiku_fields[f] for f in carried})
    return out, carried


# --- Cams with no ski run in view (12-17) -----------------------------------------------------------------
# The readers answer snow cover "unknown" when no run is in view; the student has no such answer and grades the
# roof, plaza, rink or mini golf it sees. Blind eyeball, 308 API-off frames 12-04..12-16 (published resorts): where a run
# is in view the student's cover is right (one frame a cam: 161 of 162 clear calls), but 30 frames showed none. So a
# cam on which Haiku left cover unknown nearly always, and Sonnet's checks mostly too, gets no student cover.
# Nothing is lost that was ever checked: an unknown is never scored, so no check stands behind those values.
NO_RUN_MIN = 10       # Haiku reads under the current cover definition before the rule can apply
NO_RUN_LAST = 40      # only the latest ones count, so a re-aimed cam recovers once Haiku reads it again
NO_RUN_HAIKU = 0.80
NO_RUN_SONNET = 0.40  # with any Sonnet check: at least this share unknown as well


def no_run_cams(con) -> set[str]:
    """Cams whose view shows no ski run, by the readers' own answers on snow cover."""
    from .verify import FIELD_DEFINED, _pv
    need = FIELD_DEFINED["snow_cover"]
    reads: dict[str, list] = {}
    for cam, pv, v in con.execute(
            "select cam, prompt_version, json_extract(fields, '$.snow_cover.value') from readings where model like 'claude-haiku%' "
            "and json_extract(fields, '$.snow_cover') is not null order by ts desc"):
        got = _pv(pv)
        if got is not None and got >= need and len(reads.setdefault(cam, [])) < NO_RUN_LAST:
            reads[cam].append(v in (None, "unknown"))
    out = {cam for cam, xs in reads.items() if len(xs) >= NO_RUN_MIN and sum(xs) / len(xs) >= NO_RUN_HAIKU}
    checks: dict[str, list] = {}
    for cam, pv, v in con.execute(
            "select v.cam, r.prompt_version, json_extract(v.fields, '$.snow_cover.value') from verifications v join readings r "
            "on r.id=v.reading_id where v.model like 'claude-sonnet%' and r.model like 'claude-haiku%' "
            "and json_extract(v.fields, '$.snow_cover') is not null"):
        got = _pv(pv)
        if cam in out and got is not None and got >= need:
            checks.setdefault(cam, []).append(v in (None, "unknown"))
    return {cam for cam in out if not checks.get(cam) or sum(checks[cam]) / len(checks[cam]) >= NO_RUN_SONNET}


def drop_no_run(cam_id: str, fields: dict, no_run: set[str], no_base: set[str] = frozenset(), no_guns: set[str] = frozenset()) -> dict:
    """A student read's fields without snow cover when the cam shows no ski run, without crowds when it shows no base, and
    without snow guns when the readers could never tell."""
    out = {"snow_cover": no_run, "base_busyness": no_base, "snowmaking": no_guns}
    return {k: v for k, v in fields.items() if cam_id not in out.get(k, ())}


# And for snow guns (12-18): on a few cams Haiku nearly always answered "unknown" and never once "on" (Timberline's lodge, whose
# chimney steam the student called guns; a Sierra cam with an iced lens). One sure "on" now decides the field, so these give none.
NO_GUNS_MIN = 40
NO_GUNS_HAIKU = 0.90


def no_guns_cams(con) -> set[str]:
    """Cams on which Haiku never saw snow guns and said it could not tell on at least NO_GUNS_HAIKU of its reads."""
    reads: dict[str, list] = {}
    for cam, v in con.execute("select cam, json_extract(fields, '$.snowmaking.value') from readings where model like 'claude-haiku%' "
                              "and json_extract(fields, '$.snowmaking') is not null"):
        reads.setdefault(cam, []).append(v)
    return {c for c, xs in reads.items() if len(xs) >= NO_GUNS_MIN and "on" not in xs
            and sum(x in (None, "unknown") for x in xs) / len(xs) >= NO_GUNS_HAIKU}


# The same for crowds (12-17): on 11 "base" cams Sonnet's checks answer "can't tell" (a golf course, a lake, mini golf, a town
# street, a forest, a deck over Lake Tahoe), while Haiku and the student said "quiet". Unknowns are never scored, so nothing showed it.
NO_BASE_MIN = 10
NO_BASE_SONNET = 0.80
# Eyeballed: the village ice rinks of Stowe and Northstar (12-21). The readers grade the skaters, which says nothing about the lifts.
NO_BASE_CAMS = {"stowe-village", "northstar-village"}

# --- Crowds that turn over by the hour (12-23) -------------------------------------------------------------
# Crowds flipped on 37 of 101 published resort-days 12-20..12-22 (lab/feed_flips.py; quiet <-> normal at Lookout Pass,
# Sugarbush, Angel Fire, Monarch, Sipapu). Against the blind eye labels of 12-17 and 12-21 (snowcam-lab labels/crowds-eye-*),
# a sure student read (0.8+) that agreed with the cam's previous read was right on 111 of 112; one that changed class was
# right on 6 of 17 (the previous value on 7). So a student "quiet/normal/busy" that differs from the same cam's previous read
# (within STEADY_H, sure) is not shown until a second read agrees. A sweeping cam (`pans: true`) changes views, not crowds: exempt.
STEADY_H = 2.5


def crowds_unsteady(con, cam_id: str, ts: str, b: dict | None) -> bool:
    """True when this cam's student crowds value `b` (read at `ts`) changes class from its previous sure read."""
    from .fusion import BUSY3, MIN_CONF
    if not isinstance(b, dict) or (b.get("conf") or 0) < MIN_CONF or b.get("value") not in BUSY3:
        return False
    row = con.execute("select model from readings where cam=? and ts=? order by id desc limit 1", (cam_id, ts)).fetchone()
    if not row or not str(row[0]).startswith("student"):
        return False
    t = datetime.fromisoformat(ts)
    prev = con.execute("select fields from readings where cam=? and ts<? and ts>=? order by ts desc limit 1",
                       (cam_id, ts, (t - timedelta(hours=STEADY_H)).isoformat())).fetchone()
    p = (json.loads(prev[0] or "{}") or {}).get("base_busyness") if prev else None
    if not isinstance(p, dict) or (p.get("conf") or 0) < MIN_CONF or p.get("value") not in BUSY3:
        return False
    return BUSY3[p["value"]] != BUSY3[b["value"]]


def no_base_cams(con) -> set[str]:
    """Cams whose view shows no base area to judge crowds by, from Sonnet's latest NO_RUN_LAST checks."""
    checks: dict[str, list] = {}
    for cam, v in con.execute("select cam, json_extract(fields, '$.base_busyness.value') from verifications where model like 'claude-sonnet%' "
                              "and json_extract(fields, '$.base_busyness') is not null order by ts desc"):
        if len(checks.setdefault(cam, [])) < NO_RUN_LAST:
            checks[cam].append(v in (None, "unknown"))
    return NO_BASE_CAMS | {c for c, xs in checks.items() if len(xs) >= NO_BASE_MIN and sum(xs) / len(xs) >= NO_BASE_SONNET}


# --- Cams the edge gate holds back for fog (12-17) ----------------------------------------------------------
# The gate drops a fogged frame before any reader sees it, so only the cams below the cloud voted and the page said
# "clear" while the upper mountain was in it (Mount Snow 12-15: summit and Somerset fogged, "clear" all day). The student
# looks at those frames; when it is sure of "poor" the cam is a witness against "clear" (fusion gives no value). It never
# publishes "fog" from them: a wet or iced lens looks the same. Blind eyeball, one held frame a cam at published resorts,
# 63 it was sure of: 46 fog or cloud, 8 covered lens, 2 gun mist, 7 borderline, none clear.
FOG_SCHEMA = """
create table if not exists fog_held (
  frame_id integer primary key, cam text not null, ts text not null, conf real
);
"""


def held_for_fog(gates_json: str | None) -> bool:
    """The frame is daylight and the visibility gate alone failed it."""
    g = json.loads(gates_json or "{}") or {}
    sun = (g.get("metrics") or {}).get("sun_elevation")
    return sun is not None and sun >= 0 and \
        [k for k, c in (g.get("checks") or {}).items() if c.get("status") == "fail"] == ["visibility"]


def moved_only(gates_json: str | None) -> bool:
    """The moved gate alone failed the frame. The cam was nudged, zoomed or swept, or the matcher slipped (136 of the 240 "zoomed" holds
    since 12-04 had a matching frame on both sides); the student does not lean on the reference. Blind eyeball 12-18, 85 such daylight
    frames at 43 cams of published resorts, 12-15..12-18: all show the resort's terrain plainly; sure snow cover 69 right / 0 wrong,
    snow guns 73 / 2. So while the API is off they are read like a frame that passed. Haiku's reads keep the gate: its prompt carries
    the old view's profile and reference."""
    checks = (json.loads(gates_json or "{}") or {}).get("checks") or {}
    return [k for k, c in checks.items() if c.get("status") == "fail"] == ["moved"]


# The other held frames (12-18): the edge ratio also falls in shade, glare, flat light and on smooth new snow, so frames that show
# the slope plainly were dropped. Blind eyeball, 107 held daylight frames 12-15..12-17 (46 cams, at most 4 each) with the student's visibility
# on clear or hazy and edge ratio 0.20+: sure snow cover 91 right of 92, snow guns 82 of 83. So while the API is off those two
# fields are stored from such frames; nothing else is (new snow, falling snow, crowds and visibility were not judged on them).
HELD_RATIO = 0.20
HELD_FIELDS = ("snow_cover", "snowmaking")
# Its visibility leans "poor" on smooth snow too (12-18: Buck Hill's only cam, a groomed slope in plain view, "No read" since 12-12
# because the reference shows bare ground). Second way in: snow cover at 0.95+ with strong edges in 10%+ of the view (gates.strong_tiles);
# fog, gun mist and a covered lens leave few. Cut-offs picked on 174 held frames labelled blind (cover 93 right / 1 wrong of the clear
# calls; 62 could not be judged, 4 of them pass the cut-offs), then tried on 80 new ones it lets in: cover 68 right, 0 wrong, 4 not
# judgeable, 8 near the good/thin line; snow guns 59 right, 1 wrong.
HELD_COVER = 0.95
HELD_TILES = 0.10


def held_fields(fields: dict, sure: dict, gates_json: str | None, tiles=lambda: 0.0) -> dict | None:
    """The sure cover and snow guns of a frame held by the visibility gate alone, when the slope is in plain view; else None.
    `tiles` gives gates.strong_tiles of the frame, worked out only when needed."""
    ratio = ((json.loads(gates_json or "{}") or {}).get("metrics") or {}).get("edge_ratio")
    if ratio is None:
        return None
    through = ratio >= HELD_RATIO and (fields.get("visibility") or {}).get("value") in ("clear", "hazy")
    cover = fields.get("snow_cover") or {}
    if not through and not (sure.get("snow_cover") and (cover.get("conf") or 0) >= HELD_COVER and tiles() >= HELD_TILES):
        return None
    return fallback_fields({f: v for f, v in fields.items() if f in HELD_FIELDS}, sure)


def log_fog(con, s: "Student", frame_id: int, cam: str, ts: str, path, read: tuple | None = None) -> bool:
    """Read one gate-held frame (`read`: its read_path answer, if known); log the cam as fogged when the student is sure.
    True when logged."""
    con.executescript(FOG_SCHEMA)
    fields, sure, _ = read or s.read_path(cam, path)
    v = fields.get("visibility") or {}
    if v.get("value") != "poor" or not sure.get("visibility"):
        return False
    con.execute("insert or ignore into fog_held(frame_id, cam, ts, conf) values (?,?,?,?)", (frame_id, cam, ts, v["conf"]))
    return True


def fogged(con, cam_id: str, since: str, upto: str = "9999") -> bool:
    """The cam's latest frame in the window was held for fog and the student agreed."""
    con.executescript(FOG_SCHEMA)
    r = con.execute("select id from frames where cam=? and ts>=? and ts<=? order by ts desc limit 1", (cam_id, since, upto)).fetchone()
    return bool(r and con.execute("select 1 from fog_held where frame_id=?", (r[0],)).fetchone())


# A covered lens looks like fog to the student (12-17: Mount Snow's Somerset cam iced over since 12-16, "clear" blanked on a bluebird
# day). Fog lifts or takes the summit with it; a trail cam the visibility gate has failed on every frame, night included, for
# LENS_HOURS while a summit cam reads sure "clear" LENS_CLEAR times is covered (or has an old reference) and is no witness. Replay
# 12-04..12-17 on 2557 held daylight frames: 8 at two cams, Somerset and Breckenridge's flat-light cam, both known not to be fog.
LENS_HOURS, LENS_FRAMES, LENS_CLEAR, LENS_CLEAR_HOURS = 24, 8, 3, 12


# The first day of a covered lens or a gun plume blanks "clear" all day before lens_covered can fire (12-20: Snowbird's db2a cam
# whited out, edge ratio 0.07, from 15Z while its three other cams passed and NWS gave 0% all day; "clear" blank on 9 of 13 passes).
# Faster rule: in dry weather (chance of precipitation at most LONE_POP for LONE_POP_H hours, checked by the caller) a cam held for
# visibility on every daylight frame for LONE_HOURS while every other trail/summit cam of the resort passes on all of its frames is
# no fog witness. Replay 12-04..12-21 (lab/lens_fast.py): fires on 5 cam-days, all seen not to be fog: Snowbird db2a (white lens),
# Sugarbush dr2py (covered lens), Bristol, Bromley and Jack Frost (snow-gun mist on the lens). Wet days are left alone: there the
# lone held cam is often a summit in cloud (Jackson Cody Bowl 12-19, Tamarack 12-19).
LONE_HOURS, LONE_FRAMES, LONE_POP, LONE_POP_H = 3, 3, 20.0, 7


def lone_fog(con, cam_id: str, others: list[str], at: str) -> bool:
    """The cam alone has been held for visibility in daylight for LONE_HOURS while every other trail/summit cam (`others`) passed."""
    from datetime import datetime, timedelta
    t = datetime.fromisoformat(at)
    lo = (t - timedelta(hours=LONE_HOURS)).isoformat()
    q = ("select ts, json_extract(gates, '$.checks.visibility.status') from frames where cam=? and ts>=? and ts<=? "
         "and json_extract(gates, '$.metrics.sun_elevation')>=0 order by ts")
    mine = con.execute(q, (cam_id, lo, at)).fetchall()
    if len(mine) < LONE_FRAMES or mine[0][0] > (t - timedelta(hours=LONE_HOURS - 1)).isoformat() or any(r[1] != "fail" for r in mine):
        return False
    seen = 0
    for o in others:
        if o == cam_id:
            continue
        rows = con.execute(q, (o, lo, at)).fetchall()
        if any(r[1] not in ("pass", "degraded") for r in rows):
            return False
        seen += bool(rows)
    return seen > 0


def lens_covered(con, cam_id: str, summits: list[str], at: str) -> bool:
    """The cam has been held for visibility for a day while a summit cam of the resort keeps reading "clear"."""
    from datetime import datetime, timedelta
    t = datetime.fromisoformat(at)
    back = lambda h: (t - timedelta(hours=h)).isoformat()
    fr = con.execute("select ts, json_extract(gates, '$.checks.visibility.status') from frames where cam=? and ts>=? and ts<=? order by ts",
                     (cam_id, back(LENS_HOURS), at)).fetchall()
    if len(fr) < LENS_FRAMES or fr[0][0] > back(LENS_HOURS - 3) or any(r[1] != "fail" for r in fr):
        return False
    return any(con.execute("select count(*) from readings where cam=? and ts>=? and ts<=? and json_extract(fields, '$.visibility.value')='clear' "
                           "and json_extract(fields, '$.visibility.conf')>=0.9", (s, back(LENS_CLEAR_HOURS), at)).fetchone()[0] >= LENS_CLEAR
               for s in summits if s != cam_id)
