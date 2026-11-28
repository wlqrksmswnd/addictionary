"""발음 오류 유형 판별(치환·탈락·삽입)과 교정 문구 연결.

입력은 모델 로그확률 [T', 40] 과 강제 정렬 결과. 판정 기준은 모두 Settings (TODO(USER) 임시값).

- 치환(substitution): 음소 구간에서 data/confusions.json 의 혼동 후보 평균 확률이 정답보다
  SUBSTITUTION_MIN_PROB_DIFF 이상 높으면 판정, heard = 그 후보. 후보 목록 밖의 음소는 판정하지 않는다.
  확률은 GOP 와 같이 GOP_EXCLUDE_BLANK=True 면 blank 를 빼고 음소끼리 다시 정규화한 값을 쓴다.
- 탈락(deletion): 구간이 DELETION_MAX_SEC 이하로 짧고, 정답 확률이 DELETION_MAX_PROB 미만이고,
  구간이 blank 나 이웃 정답 음소로 설명될 때(= 그 자리에 다른 소리가 없음). 다른 음소가 뚜렷하면
  목록 밖 치환일 수 있으므로 판정하지 않는다. 범위는 DELETION_SCOPE.
  정답 확률은 치환·GOP 와 같은 값(GOP_EXCLUDE_BLANK=True 면 blank 를 뺀 음소 확률)을 쓴다. 실제 CTC 모델은
  소리마다 1~2프레임만 내고 나머지는 blank 라, blank 포함 원래 확률로는 맞게 낸 소리도 낮게 나와 탈락으로
  오판했다 (예: the 의 DH 원래 0.16 / blank 제외 0.96). '그 자리가 무엇으로 설명되는지'는 원래 확률로 본다.
- 삽입(insertion): 정렬상 blank 인 구간에서 한 모음의 확률이 INSERTION_MIN_PROB 이상으로
  INSERTION_MIN_SEC 이상 이어질 때. 이웃 음소의 연장으로 볼 수 있는 모음(이웃의 정답 음소나
  이웃 구간에서 가장 우세한 음소)은 제외한다.
- 교정 문구: data/corrections.json. 파일이 바뀌면 다음 호출에서 다시 읽는다(서버 재시작 불필요).
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import torch
from torch import Tensor

from app.core.config import Settings, get_settings
from app.core.constants import ARPABET_PHONEMES, BLANK_INDEX, INDEX_TO_PHONEME, PHONEME_TO_INDEX, VOWELS
from app.schemas.evaluate import ErrorType
from app.services.alignment import AlignmentResult, PhonemeSegment, frames_to_sec
from app.services.g2p import G2PResult

BACKEND_ROOT = Path(__file__).resolve().parents[2]
_VALID = frozenset(ARPABET_PHONEMES)
_VOWEL_IDS = sorted(PHONEME_TO_INDEX[v] for v in VOWELS)


class ErrorDataError(ValueError):
    """confusions.json / corrections.json 형식 오류."""


# ---------------------------------------------------------------------------
# 데이터 파일 (수정 시각이 바뀌면 다시 읽음)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Corrections:
    substitution: dict[str, dict[str, str]]
    deletion_word_final: dict[str, str]
    deletion_other: dict[str, str]
    insertion: dict[str, str]
    low_score_general: str | None = None
    low_score_by_phoneme: dict[str, str] = field(default_factory=dict)

    def low_score_tip(self, expected: str) -> str | None:
        """오류 유형은 판정하지 않았지만 점수가 낮은 음소용 안내 (음소별 문구 → 일반 문구)."""
        return self.low_score_by_phoneme.get(expected, self.low_score_general)

    def tip(self, error_type: ErrorType, expected: str | None, heard: str | None,
            word_final: bool = False) -> str | None:
        if error_type == "substitution":
            return self.substitution.get(expected or "", {}).get(heard or "")
        if error_type == "deletion":
            if word_final and expected in self.deletion_word_final:
                return self.deletion_word_final[expected]
            return self.deletion_other.get(expected or "")
        if error_type == "insertion":
            return self.insertion.get(heard or "")
        return None


def _resolve(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else BACKEND_ROOT / p


_cache: dict[Path, tuple[float, Any]] = {}
_cache_lock = threading.Lock()


def _load_json(path: Path, parse) -> Any:
    mtime = path.stat().st_mtime
    with _cache_lock:
        hit = _cache.get(path)
        if hit and hit[0] == mtime:
            return hit[1]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ErrorDataError(f"{path.name}: JSON 형식 오류 ({e})") from e
    value = parse(raw, path.name)
    with _cache_lock:
        _cache[path] = (mtime, value)
    return value


def _entries(obj: Any, where: str) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ErrorDataError(f"{where}: 객체({{...}})여야 합니다")
    return {k: v for k, v in obj.items() if not k.startswith("_")}


def _phoneme(p: Any, where: str) -> str:
    if p not in _VALID:
        raise ErrorDataError(f"{where}: 알 수 없는 음소 {p!r} (ARPAbet 39개, 강세 숫자 없이)")
    return p


def _text(t: Any, where: str) -> str:
    if not isinstance(t, str) or not t.strip():
        raise ErrorDataError(f"{where}: 문구는 비어 있지 않은 문자열이어야 합니다")
    return t.strip()


def _parse_confusions(raw: Any, name: str) -> dict[str, tuple[str, ...]]:
    out = {}
    for expected, cands in _entries(raw, name).items():
        where = f"{name} > {expected}"
        _phoneme(expected, where)
        if not isinstance(cands, list):
            raise ErrorDataError(f"{where}: 후보는 배열([...])이어야 합니다")
        cands = tuple(_phoneme(c, where) for c in cands)
        if expected in cands:
            raise ErrorDataError(f"{where}: 자기 자신을 후보로 넣을 수 없습니다")
        out[expected] = cands
    return out


def _parse_corrections(raw: Any, name: str) -> Corrections:
    top = _entries(raw, name)
    unknown = set(top) - {"substitution", "deletion", "insertion", "low_score"}
    if unknown:
        raise ErrorDataError(f"{name}: 알 수 없는 항목 {sorted(unknown)}")

    sub: dict[str, dict[str, str]] = {}
    for expected, heards in _entries(top.get("substitution", {}), f"{name} > substitution").items():
        where = f"{name} > substitution > {expected}"
        _phoneme(expected, where)
        sub[expected] = {_phoneme(h, where): _text(t, f"{where} > {h}") for h, t in _entries(heards, where).items()}

    deletion = _entries(top.get("deletion", {}), f"{name} > deletion")
    unknown = set(deletion) - {"word_final", "other"}
    if unknown:
        raise ErrorDataError(f"{name} > deletion: word_final / other 만 쓸 수 있습니다 (받은 값 {sorted(unknown)})")

    def flat(obj: Any, where: str) -> dict[str, str]:
        return {_phoneme(p, where): _text(t, f"{where} > {p}") for p, t in _entries(obj, where).items()}

    low = _entries(top.get("low_score", {}), f"{name} > low_score")
    unknown = set(low) - {"general", "by_phoneme"}
    if unknown:
        raise ErrorDataError(f"{name} > low_score: general / by_phoneme 만 쓸 수 있습니다 (받은 값 {sorted(unknown)})")
    general = _text(low["general"], f"{name} > low_score > general") if "general" in low else None

    return Corrections(
        substitution=sub,
        deletion_word_final=flat(deletion.get("word_final", {}), f"{name} > deletion > word_final"),
        deletion_other=flat(deletion.get("other", {}), f"{name} > deletion > other"),
        insertion=flat(top.get("insertion", {}), f"{name} > insertion"),
        low_score_general=general,
        low_score_by_phoneme=flat(low.get("by_phoneme", {}), f"{name} > low_score > by_phoneme"),
    )


def load_confusions(settings: Settings | None = None) -> dict[str, tuple[str, ...]]:
    return _load_json(_resolve((settings or get_settings()).CONFUSIONS_PATH), _parse_confusions)


def load_corrections(settings: Settings | None = None) -> Corrections:
    return _load_json(_resolve((settings or get_settings()).CORRECTIONS_PATH), _parse_corrections)


# ---------------------------------------------------------------------------
# 판정 결과
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PhonemeJudgement:
    error_type: ErrorType | None  # substitution | deletion | None (insertion 은 Insertion 으로 따로)
    heard: str | None  # substitution: 후보 음소, deletion: None, 정상: 정답 음소
    tip: str | None
    expected_prob: float  # 구간 평균 정답 확률 (비교에 쓴 값)
    best_candidate: str | None = None
    best_candidate_prob: float | None = None


@dataclass(frozen=True)
class Insertion:
    after_index: int  # 이 정답 음소 뒤에 끼어듦 (-1 = 첫 음소 앞)
    word_index: int  # 붙일 단어
    phoneme: str
    start_frame: int
    end_frame: int
    mean_prob: float
    tip: str | None

    @property
    def start_sec(self) -> float:
        return frames_to_sec(self.start_frame)

    @property
    def end_sec(self) -> float:
        return frames_to_sec(self.end_frame)


@dataclass(frozen=True)
class ErrorReport:
    judgements: list[PhonemeJudgement]  # 정답 음소마다 하나
    insertions: list[Insertion]


# ---------------------------------------------------------------------------
# 판정
# ---------------------------------------------------------------------------
def _phoneme_probs(log_probs: Tensor, exclude_blank: bool) -> Tensor:
    """비교용 확률 [T', 40]. exclude_blank 면 blank 를 0 으로 두고 음소끼리 합이 1 이 되게 정규화."""
    probs = log_probs.to(torch.float64).exp()
    if exclude_blank:
        probs = probs.clone()
        probs[:, BLANK_INDEX] = 0.0
        probs = probs / probs.sum(dim=1, keepdim=True).clamp_min(1e-12)
    return probs


def _word_final_flags(g2p: G2PResult) -> list[bool]:
    m = g2p.phoneme_to_word
    return [i == len(m) - 1 or m[i + 1] != m[i] for i in range(len(m))]


def _dominant(raw_probs: Tensor, start: int, end: int) -> int:
    """구간에서 평균 확률이 가장 높은 클래스 (blank 포함)."""
    return int(raw_probs[start:end].mean(dim=0).argmax())


def _judge_substitution(cmp_probs: Tensor, seg: PhonemeSegment, candidates: tuple[str, ...],
                        min_diff: float) -> tuple[str | None, str | None, float | None, float]:
    """(판정된 heard 또는 None, 가장 높은 후보, 그 후보 확률, 정답 확률)."""
    window = cmp_probs[seg.start_frame:seg.end_frame]
    expected_prob = float(window[:, seg.phoneme_id].mean())
    if not candidates:
        return None, None, None, expected_prob
    cand_probs = {c: float(window[:, PHONEME_TO_INDEX[c]].mean()) for c in candidates}
    best = max(cand_probs, key=cand_probs.get)
    heard = best if cand_probs[best] - expected_prob >= min_diff else None
    return heard, best, cand_probs[best], expected_prob


def _is_deletion(raw_probs: Tensor, cmp_probs: Tensor, segments: list[PhonemeSegment], k: int, word_final: bool,
                 s: Settings) -> bool:
    """raw_probs: blank 포함 원래 확률 (구간을 무엇이 차지하는지), cmp_probs: 정답 확률 비교용 (치환·GOP 와 같은 값)."""
    seg = segments[k]
    is_consonant = seg.phoneme not in VOWELS
    if s.DELETION_SCOPE == "word_final_consonant" and not (is_consonant and word_final):
        return False
    if s.DELETION_SCOPE == "consonant" and not is_consonant:
        return False
    if frames_to_sec(seg.num_frames) > s.DELETION_MAX_SEC:
        return False
    if float(cmp_probs[seg.start_frame:seg.end_frame, seg.phoneme_id].mean()) >= s.DELETION_MAX_PROB:
        return False
    # 그 자리를 blank(무음)나 이웃 음소(정답 음소 또는 이웃 구간에서 실제로 우세한 소리)가 차지하고 있어야
    # 탈락. 그 밖의 음소가 뚜렷하면 목록 밖 치환일 수 있으므로 판정 보류
    neighbours = set()
    for j in (k - 1, k + 1):
        if 0 <= j < len(segments):
            neighbours.add(segments[j].phoneme_id)
            neighbours.add(_dominant(raw_probs, segments[j].start_frame, segments[j].end_frame))
    return _dominant(raw_probs, seg.start_frame, seg.end_frame) in {BLANK_INDEX, *neighbours}


def _find_insertions(raw_probs: Tensor, alignment: AlignmentResult, g2p: G2PResult,
                     corrections: Corrections, s: Settings) -> list[Insertion]:
    segments = alignment.segments
    labels = alignment.frame_labels
    n = len(labels)
    min_frames = max(1, round(s.INSERTION_MIN_SEC / frames_to_sec(1)))
    vowel_probs = raw_probs[:, _VOWEL_IDS]  # [T', 15]
    top_val, top_idx = vowel_probs.max(dim=1)

    # 각 프레임이 어느 정답 음소 '뒤'에 있는지 (-1 = 첫 음소 앞)
    after = [-1] * n
    k = -1
    for t in range(n):
        while k + 1 < len(segments) and segments[k + 1].start_frame <= t:
            k += 1
        after[t] = k

    def neighbour_ids(k: int) -> set[int]:
        ids = set()
        for j in (k, k + 1):
            if 0 <= j < len(segments):
                seg = segments[j]
                ids.add(seg.phoneme_id)
                ids.add(_dominant(raw_probs, seg.start_frame, seg.end_frame))
        return ids

    out: list[Insertion] = []
    t = 0
    while t < n:
        vowel = _VOWEL_IDS[int(top_idx[t])]
        if labels[t] != BLANK_INDEX or float(top_val[t]) < s.INSERTION_MIN_PROB:
            t += 1
            continue
        start = t
        while (t < n and labels[t] == BLANK_INDEX and float(top_val[t]) >= s.INSERTION_MIN_PROB
               and _VOWEL_IDS[int(top_idx[t])] == vowel and after[t] == after[start]):
            t += 1
        k = after[start]
        if t - start >= min_frames and vowel not in neighbour_ids(k):
            phoneme = INDEX_TO_PHONEME[vowel]
            word = g2p.phoneme_to_word[k] if k >= 0 else 0  # 앞 음소의 단어에 붙인다 (어말 모음 삽입)
            out.append(Insertion(
                after_index=k, word_index=word, phoneme=phoneme, start_frame=start, end_frame=t,
                mean_prob=float(raw_probs[start:t, vowel].mean()),
                tip=corrections.tip("insertion", None, phoneme),
            ))
    return out


def detect_errors(log_probs: Tensor, alignment: AlignmentResult, g2p: G2PResult,
                  settings: Settings | None = None) -> ErrorReport:
    s = settings or get_settings()
    if len(alignment.segments) != len(g2p.phonemes):
        raise ValueError("alignment does not match G2P phoneme sequence")

    confusions = load_confusions(s)
    corrections = load_corrections(s)
    raw_probs = log_probs.to(torch.float64).exp()
    cmp_probs = _phoneme_probs(log_probs, s.GOP_EXCLUDE_BLANK)
    word_final = _word_final_flags(g2p)

    judgements = []
    for k, seg in enumerate(alignment.segments):
        heard, best, cand_prob, expected_prob = _judge_substitution(
            cmp_probs, seg, confusions.get(seg.phoneme, ()), s.SUBSTITUTION_MIN_PROB_DIFF)
        if heard is not None:
            error: ErrorType | None = "substitution"
        elif _is_deletion(raw_probs, cmp_probs, alignment.segments, k, word_final[k], s):
            error = "deletion"
        else:
            error = None
        judgements.append(PhonemeJudgement(
            error_type=error,
            heard=heard if error == "substitution" else (None if error == "deletion" else seg.phoneme),
            tip=corrections.tip(error, seg.phoneme, heard, word_final[k]) if error else None,
            expected_prob=expected_prob,
            best_candidate=best,
            best_candidate_prob=cand_prob,
        ))

    insertions = _find_insertions(raw_probs, alignment, g2p, corrections, s)
    return ErrorReport(judgements=judgements, insertions=insertions)
