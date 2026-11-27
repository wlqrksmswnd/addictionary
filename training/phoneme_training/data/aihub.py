"""AI Hub '교육용 한국인의 영어 음성 데이터' 어댑터.

라벨 JSON (utf-8-sig)
- itemScript.contents: 문장 목록 (한 파일에 여러 문장이 들어 있을 수 있다). 문장마다 sentence,
  transAnsw(표준 발음 IPA), phonemeText(실제 발음 IPA), tagging(C/I/D/S/O). 세 시퀀스는 공백 구분 토큰이고
  문장 안에서 길이가 같다. 빈칸은 '***'.
  음성은 파일의 문장 전체를 읽은 것이므로 **contents 의 모든 문장을 순서대로 공백으로 이어 붙여** 한 발화로 쓴다
  (첫 문장만 쓰면 나머지 문장이 '삽입'으로 잡혀 PER 이 크게 오른다).
- itemScript.rating: articulationScore, prosodyScore / recorder.recorderId: 화자 / fileNm + ".wav": 음성

학습 정답 = phonemeText 에서 '***' 를 뺀 열을 IPA→ARPAbet 39 로 바꾼 것 (data/ipa.py, configs/ipa_to_arpabet.json).
transAnsw(표준 발음)와 tagging 은 정답에 쓰지 않고 Sample.meta 에 보관한다 (오류 검출 평가용).

분할: 음성은 VS(Validation)만 있으므로 그 안에서 **화자(recorderId) 단위**로 train / valid / test 를 나눈다
(기본 약 80/10/10, 시드 설정). 같은 화자의 문장이 양쪽에 섞이지 않는다. 화자 배정은
<cache_dir>/aihub_speaker_split.json 에 저장되고, 이후에는 이 파일을 그대로 쓴다.
train 만 학습 소스가 될 수 있고 valid/test 는 is_eval_split=True (mixing.py 가 학습 유입을 거부).

제외 규칙 (첫 번째로 걸린 이유 하나로 집계 → 변환 리포트 JSON). 문장 하나라도 걸리면 파일 전체를 제외한다.
- null_field: 어느 문장이든 필드가 비었거나 contents 가 없음
- length_mismatch: 어느 문장이든 transAnsw/phonemeText/tagging 토큰 수가 다름 (이어 붙이기 전에 문장별로 검사 —
  이어 붙인 뒤 길이가 우연히 맞는 경우를 막는다)
- 그 뒤 검사는 이어 붙인 결과에 적용
bad_json · null_field · length_mismatch · tag_O · bad_tag · junk_standard(표준 쪽 쓰레기 기호) ·
unmapped_standard · unmapped_actual · empty_actual · audio_missing

변환 통계만 보기 (학습 없이):
    python -m phoneme_training.data.aihub --label-root <라벨 폴더> --audio-root <음성 폴더> --out report.json
"""

from __future__ import annotations

import argparse
import json
import logging
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .audio import audio_duration
from .base import DatasetAdapter, Sample, register
from .ipa import IpaConverter

logger = logging.getLogger(__name__)

SPLITS = ("train", "valid", "test")
TAGS = frozenset("CIDSO")
SPLIT_FILE = "aihub_speaker_split.json"
REPORT_FILE = "aihub_conversion_report.json"


@dataclass
class Record:
    file_nm: str
    speaker: str
    sentence: str
    standard: list[str]
    actual: list[str]
    tagging: list[str]
    phonemes: list[str]
    canonical: list[str]
    rating: dict[str, Any]
    label_path: str


@dataclass
class ConversionStats:
    labels: int = 0
    kept: int = 0
    excluded: Counter = field(default_factory=Counter)
    excluded_examples: dict = field(default_factory=lambda: defaultdict(list))
    unmapped_actual: Counter = field(default_factory=Counter)
    unmapped_standard: Counter = field(default_factory=Counter)
    junk_standard: Counter = field(default_factory=Counter)
    lone_actual: Counter = field(default_factory=Counter)
    lone_standard: Counter = field(default_factory=Counter)
    er_merged_actual: int = 0
    er_merged_standard: int = 0
    er_candidates_actual: int = 0
    er_blocked_actual: int = 0
    er_sentences_actual: int = 0

    def exclude(self, reason: str, where: str) -> None:
        self.excluded[reason] += 1
        if len(self.excluded_examples[reason]) < 5:
            self.excluded_examples[reason].append(where)

    def to_dict(self) -> dict[str, Any]:
        return {
            "labels": self.labels, "kept": self.kept, "excluded_total": sum(self.excluded.values()),
            "excluded": dict(self.excluded.most_common()), "excluded_examples": dict(self.excluded_examples),
            "unmapped_actual": dict(self.unmapped_actual.most_common()),
            "unmapped_standard": dict(self.unmapped_standard.most_common()),
            "junk_standard": dict(self.junk_standard.most_common()),
            "lone_vowels_actual": dict(self.lone_actual), "lone_vowels_standard": dict(self.lone_standard),
            "er_merge": {"merged_actual": self.er_merged_actual, "merged_standard": self.er_merged_standard,
                         "candidates_actual": self.er_candidates_actual,
                         "sentences_with_candidate_actual": self.er_sentences_actual,
                         "blocked_before_vowel_actual": self.er_blocked_actual},
        }


def _get(d: Any, *keys: Any) -> Any:
    for k in keys:
        if d is None:
            return None
        try:
            d = d[k]
        except (KeyError, IndexError, TypeError):
            return None
    return d


def _empty(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def parse_label(path: Path, conv: IpaConverter, stats: ConversionStats) -> Record | None:
    """라벨 JSON 하나 → Record, 제외면 None (stats 에 이유 기록)."""
    stats.labels += 1
    where = path.name
    try:
        d = json.loads(path.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        stats.exclude("bad_json", where)
        return None
    contents = _get(d, "itemScript", "contents")
    speaker, file_nm = _get(d, "recorder", "recorderId"), _get(d, "fileNm")
    keys = ("sentence", "transAnsw", "phonemeText", "tagging")
    sentences = [{k: _get(c, k) for k in keys} for c in contents] if isinstance(contents, list) else []
    if not sentences or any(_empty(v) for f in sentences for v in f.values()) or _empty(speaker) or _empty(file_nm):
        stats.exclude("null_field", where)
        return None
    # 문장별로 토큰 수 검사 (이어 붙인 뒤 길이가 우연히 맞는 경우를 막는다)
    for f in sentences:
        n_std, n_act, n_tag = (len(str(f[k]).split()) for k in ("transAnsw", "phonemeText", "tagging"))
        if not (n_std == n_act == n_tag):
            stats.exclude("length_mismatch", where)
            return None
    # 모든 문장을 순서대로 공백으로 이어 붙인다 (음성은 문장 전체를 읽은 것)
    joined = {k: " ".join(str(f[k]).strip() for f in sentences) for k in keys}
    std, act, tag = (joined[k].split() for k in ("transAnsw", "phonemeText", "tagging"))
    if "O" in tag:
        stats.exclude("tag_O", where)
        return None
    if any(t not in TAGS for t in tag):
        stats.exclude("bad_tag", where)
        return None
    junk = [t for t in std if conv.is_junk(t)]
    if junk:
        stats.junk_standard.update(conv.clean(t) for t in junk)
        stats.exclude("junk_standard", where)
        return None
    canon = conv.convert(std)
    if canon.unmapped:
        stats.unmapped_standard.update(canon.unmapped)
        stats.exclude("unmapped_standard", where)
        return None
    actual = conv.convert(act)
    if actual.unmapped:
        stats.unmapped_actual.update(actual.unmapped)
        stats.exclude("unmapped_actual", where)
        return None
    if not actual.phonemes:
        stats.exclude("empty_actual", where)
        return None
    stats.lone_actual.update(actual.lone)
    stats.lone_standard.update(canon.lone)
    stats.er_merged_actual += actual.er_merged
    stats.er_merged_standard += canon.er_merged
    stats.er_blocked_actual += actual.er_blocked
    cand = conv.er_candidates(act)
    stats.er_candidates_actual += cand
    stats.er_sentences_actual += cand > 0
    rating = _get(d, "itemScript", "rating") or {}
    return Record(str(file_nm), str(speaker), joined["sentence"], std, act, tag, actual.phonemes,
                  canon.phonemes, {k: rating.get(k) for k in ("articulationScore", "prosodyScore")}, str(path))


def split_speakers(speakers: list[str], seed: int, valid_fraction: float, test_fraction: float) -> dict[str, str]:
    """화자 목록 → {화자: train|valid|test}. 정렬 후 시드로 섞어 앞에서부터 test, valid, 나머지 train."""
    spk = sorted(set(speakers))
    random.Random(seed).shuffle(spk)
    n = len(spk)
    n_test = round(n * test_fraction)
    n_valid = round(n * valid_fraction)
    if n >= 3 and valid_fraction > 0 and n_valid == 0:
        n_valid = 1
    if n >= 3 and test_fraction > 0 and n_test == 0:
        n_test = 1
    out = {}
    for i, s in enumerate(spk):
        out[s] = "test" if i < n_test else "valid" if i < n_test + n_valid else "train"
    return out


def load_or_make_split(path: Path | None, speakers: list[str], seed: int, valid_fraction: float,
                       test_fraction: float) -> dict[str, str]:
    params = {"seed": seed, "valid_fraction": valid_fraction, "test_fraction": test_fraction}
    if path and path.is_file():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if {k: saved.get(k) for k in params} != params:
            raise ValueError(f"{path} 의 분할 설정 {({k: saved.get(k) for k in params})} 이 현재 설정 {params} 과 "
                             "다릅니다. 기존 분할을 버리려면 파일을 지우세요 (이미 학습한 모델이 있으면 검증 화자가 바뀝니다).")
        assign = {s: sp for sp in SPLITS for s in saved[sp]}
        missing = sorted(set(speakers) - set(assign))
        if missing:
            raise ValueError(f"{path} 에 없는 화자 {len(missing)}명: {missing[:5]}. 데이터가 바뀌었다면 파일을 지우고 다시 나누세요.")
        return assign
    assign = split_speakers(speakers, seed, valid_fraction, test_fraction)
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        by = {sp: sorted(s for s, v in assign.items() if v == sp) for sp in SPLITS}
        path.write_text(json.dumps({**params, **{f"n_{k}": len(v) for k, v in by.items()}, **by},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
        logger.info("화자 분할 저장: %s (train %d · valid %d · test %d명)", path, *(len(by[s]) for s in SPLITS))
    return assign


def index_audio(audio_root: Path) -> dict[str, Path]:
    idx: dict[str, Path] = {}
    dup = 0
    for p in audio_root.rglob("*.wav"):
        if p.stem in idx:
            dup += 1
            continue
        idx[p.stem] = p
    if dup:
        logger.warning("이름이 같은 wav %d개는 첫 번째만 사용", dup)
    return idx


def scan(label_root: Path, conv: IpaConverter, label_glob: str = "**/*.json") -> tuple[list[Record], list[str],
                                                                                         ConversionStats]:
    """→ (변환된 Record, 라벨에 나온 전체 화자(제외 문장 포함), 통계)."""
    labels = sorted(label_root.glob(label_glob))
    if not labels:
        raise FileNotFoundError(f"{label_root} 에서 라벨 파일({label_glob})을 찾지 못했습니다.")
    stats = ConversionStats()
    records, speakers = [], set()
    for p in labels:
        r = parse_label(p, conv, stats)
        if r is not None:
            records.append(r)
            speakers.add(r.speaker)
        else:
            try:  # 제외된 문장의 화자도 분할에 넣어, 제외 규칙이 바뀌어도 화자 배정이 흔들리지 않게
                spk = _get(json.loads(p.read_text(encoding="utf-8-sig")), "recorder", "recorderId")
                if spk is not None:
                    speakers.add(str(spk))
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
    return records, sorted(speakers), stats


@register("aihub")
class AihubAdapter(DatasetAdapter):
    """
    Args:
        split: train | valid | test (VS 데이터를 화자 단위로 나눈 것)
        label_root: 라벨 JSON 폴더 (VL), audio_root: 음성 폴더 (VS). 하위 폴더까지 찾는다
        split_seed / valid_fraction / test_fraction: 화자 분할 (기본 0 / 0.1 / 0.1 → 약 80/10/10)
        merge_er: ə(ɜ) + r(음절 끝) → ER (기본 True)
        ipa_table: 변환표 JSON (기본 training/configs/ipa_to_arpabet.json)
        speaker_split_path: 화자 배정 파일 (기본 <cache_dir>/aihub_speaker_split.json)
    """

    def __init__(self, split: str, label_root: str = "/content/data/aihub/labels",
                 audio_root: str = "/content/data/aihub/audio", label_glob: str = "**/*.json", split_seed: int = 0,
                 valid_fraction: float = 0.1, test_fraction: float = 0.1, merge_er: bool = True,
                 ipa_table: str | None = None, speaker_split_path: str | None = None, **kwargs) -> None:
        if split not in SPLITS:
            raise ValueError(f"AI Hub split 은 {SPLITS} 중 하나 (VS 를 화자 단위로 나눈 것): {split!r}")
        super().__init__(split, **kwargs)
        self.label_root, self.audio_root = Path(label_root), Path(audio_root)
        self.label_glob = label_glob
        self.split_seed, self.valid_fraction, self.test_fraction = split_seed, valid_fraction, test_fraction
        self.merge_er = merge_er
        self.conv = IpaConverter(ipa_table, merge_er=merge_er)
        if speaker_split_path:
            self.split_path: Path | None = Path(speaker_split_path)
        else:
            self.split_path = self.cache_dir / SPLIT_FILE if self.cache_dir else None

    @property
    def is_eval_split(self) -> bool:
        return self.split != "train"

    def cache_key(self) -> str:
        return f"aihub_{self.split}_seed{self.split_seed}_er{int(self.merge_er)}"

    def build(self) -> list[Sample]:
        if not self.label_root.is_dir():
            raise FileNotFoundError(f"AI Hub 라벨 폴더가 없습니다: {self.label_root}")
        if not self.audio_root.is_dir():
            raise FileNotFoundError(f"AI Hub 음성 폴더가 없습니다: {self.audio_root}")
        records, speakers, stats = scan(self.label_root, self.conv, self.label_glob)
        assign = load_or_make_split(self.split_path, speakers, self.split_seed, self.valid_fraction,
                                    self.test_fraction)
        audio = index_audio(self.audio_root)
        samples, per_split = [], Counter()
        for r in records:
            path = audio.get(r.file_nm) or audio.get(Path(r.file_nm).stem)
            if path is None:
                stats.exclude("audio_missing", r.file_nm)
                continue
            stats.kept += 1
            sp = assign[r.speaker]
            per_split[sp] += 1
            if sp != self.split:
                continue
            meta = {"speaker": r.speaker, "sentence": r.sentence, "canonical": r.canonical,
                    "standard_ipa": r.standard, "actual_ipa": r.actual, "tagging": r.tagging, **r.rating}
            samples.append(Sample(str(path), tuple(r.phonemes), audio_duration(path), r.file_nm,
                                  f"aihub/{self.split}", meta))
        report = {**stats.to_dict(), "merge_er": self.merge_er, "split_seed": self.split_seed,
                  "speakers": {sp: sum(v == sp for v in assign.values()) for sp in SPLITS},
                  "utterances": {sp: per_split[sp] for sp in SPLITS}}
        logger.info("[aihub] 라벨 %d · 사용 %d · 제외 %s · 매핑 안 됨(실제) %s", stats.labels, stats.kept,
                    dict(stats.excluded), dict(stats.unmapped_actual.most_common(10)))
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            (self.cache_dir / REPORT_FILE).write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                                      encoding="utf-8")
        return samples


def main(argv: list[str] | None = None) -> dict[str, Any]:
    ap = argparse.ArgumentParser(description="AI Hub 라벨 변환 통계 (학습 없이)")
    ap.add_argument("--label-root", required=True)
    ap.add_argument("--audio-root", default=None, help="주면 음성 파일 존재도 확인")
    ap.add_argument("--label-glob", default="**/*.json")
    ap.add_argument("--merge-er", default="true", choices=["true", "false"])
    ap.add_argument("--ipa-table", default=None)
    ap.add_argument("--split-seed", type=int, default=0)
    ap.add_argument("--valid-fraction", type=float, default=0.1)
    ap.add_argument("--test-fraction", type=float, default=0.1)
    ap.add_argument("--out", default="aihub_conversion_report.json")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    conv = IpaConverter(args.ipa_table, merge_er=args.merge_er == "true")
    records, speakers, stats = scan(Path(args.label_root), conv, args.label_glob)
    if args.audio_root:
        audio = index_audio(Path(args.audio_root))
        kept = []
        for r in records:
            if r.file_nm in audio:
                kept.append(r)
            else:
                stats.exclude("audio_missing", r.file_nm)
        records = kept
    stats.kept = len(records)
    assign = split_speakers(speakers, args.split_seed, args.valid_fraction, args.test_fraction)
    report = {**stats.to_dict(), "merge_er": args.merge_er == "true",
              "speakers": {sp: sum(v == sp for v in assign.values()) for sp in SPLITS},
              "utterances": {sp: sum(assign[r.speaker] == sp for r in records) for sp in SPLITS}}
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("labels", "kept", "excluded", "unmapped_actual", "unmapped_standard",
                                             "lone_vowels_actual", "er_merge", "speakers", "utterances")},
                     ensure_ascii=False, indent=1))
    return report


if __name__ == "__main__":
    main()
