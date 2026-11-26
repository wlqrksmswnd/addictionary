"""AI Hub '교육용 한국인의 영어 음성 데이터' 어댑터 — **자리만 만든 상태** (라벨 형식 미확인).

동작 방식
- `<root>/<split>/` 아래의 라벨 JSON(label_glob)을 하나씩 라벨 파서에 넘긴다.
- 라벨 파서: `(json 경로, 분할 폴더) -> list[AihubItem]`. 한 JSON 에 발화가 여러 개여도 된다.
- AihubItem 에 음소열(phonemes)이 있으면 그대로, 없으면 문장(text)을 g2p 로 바꾼다.

라벨 형식을 확인하면 할 일 (TODO(USER))
1. 아래 `parse_default` 를 구현하거나, 새 파서를 `@register_label_parser("이름")` 으로 등록하고
   설정의 `label_parser: 이름` 으로 고른다.
2. 폴더 구조에 맞게 `label_glob` 과 오디오 경로 계산을 맞춘다 (AI Hub 는 보통 '원천데이터'(음성) /
   '라벨링데이터'(JSON) 폴더가 나뉘어 있고 압축 파일 이름에 TS_/TL_/VS_/VL_ 접두어가 붙는다 — 실제 구조 확인 필요).
3. **라벨이 '실제로 발음한 음소'인지 '읽어야 할 문장'인지 확인.** 발음 교정 모델은 학습자가 실제로 낸 소리를 맞혀야
   하므로, 문장만 있다면 g2p 정답(원어민 기준)이 학습자 발음과 다를 수 있다 → 학습에 그대로 쓰면 오류를 '정답'으로
   덮어쓰게 배울 위험이 있다. 실제 발음 전사(또는 발음 평가 점수)가 있으면 그 필드를 우선 쓴다.
4. 분할: 학습에는 Training 만, 검증에는 Validation 만 쓴다 (Validation 을 학습 소스로 넣으면 mixing.py 가 거부).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .audio import audio_duration
from .base import DatasetAdapter, Sample, register

logger = logging.getLogger(__name__)

SPLITS = ("Training", "Validation")


@dataclass
class AihubItem:
    audio_path: str  # 절대 경로 또는 분할 폴더 기준 상대 경로
    text: str | None = None  # 읽은 문장 (phonemes 가 없을 때 g2p)
    phonemes: list[str] | None = None  # ARPAbet (강세 숫자 있어도 됨 → 제거)
    utt_id: str = ""


LabelParser = Callable[[Path, Path], list[AihubItem]]
LABEL_PARSERS: dict[str, LabelParser] = {}


def register_label_parser(name: str):
    def deco(fn: LabelParser) -> LabelParser:
        LABEL_PARSERS[name] = fn
        return fn
    return deco


@register_label_parser("default")
def parse_default(json_path: Path, split_dir: Path) -> list[AihubItem]:
    # TODO(USER): AI Hub JSON 라벨 형식 확인 후 구현. 필요한 정보:
    #   - 오디오 파일 이름/경로 필드 (예: "fileName", "audio_path" ...) 와 원천데이터 폴더 위치
    #   - 문장 필드, 실제 발음 전사 필드(있다면), 화자·발음 점수 필드(있다면)
    #   - 한 JSON 당 발화 수 (1개 / 여러 개)
    # 예시 골격:
    #   d = json.loads(json_path.read_text(encoding="utf-8"))
    #   return [AihubItem(audio_path=str(split_dir / "원천데이터" / d["fileName"]), text=d["transcription"],
    #                     utt_id=json_path.stem)]
    raise NotImplementedError(
        "AI Hub 라벨 파서가 아직 없습니다 (TODO(USER)): training/phoneme_training/data/aihub.py 의 parse_default 를 "
        "구현하거나 register_label_parser 로 파서를 등록하고 설정의 label_parser 로 고르세요.")


@register("aihub")
class AihubAdapter(DatasetAdapter):
    def __init__(self, split: str, root: str = "/content/data/aihub", label_glob: str = "**/*.json",
                 label_parser: str = "default", **kwargs) -> None:
        if split not in SPLITS:
            raise ValueError(f"AI Hub split 은 {SPLITS} 중 하나: {split!r}")
        super().__init__(split, **kwargs)
        self.root = Path(root)
        self.label_glob = label_glob
        if label_parser not in LABEL_PARSERS:
            raise KeyError(f"모르는 label_parser {label_parser!r}. 등록된 파서: {sorted(LABEL_PARSERS)}")
        self.label_parser_name = label_parser
        self.parser = LABEL_PARSERS[label_parser]

    @property
    def is_eval_split(self) -> bool:
        return self.split == "Validation"

    def cache_key(self) -> str:
        return f"aihub_{self.split}_{self.label_parser_name}"

    def build(self) -> list[Sample]:
        from ..g2p import strip_stress

        split_dir = self.root / self.split
        if not split_dir.is_dir():
            raise FileNotFoundError(f"AI Hub 폴더가 없습니다: {split_dir}")
        labels = sorted(split_dir.glob(self.label_glob))
        if not labels:
            raise FileNotFoundError(f"{split_dir} 에서 라벨 파일({self.label_glob})을 찾지 못했습니다.")
        samples: list[Sample] = []
        for jp in labels:
            for item in self.parser(jp, split_dir):
                path = Path(item.audio_path)
                path = path if path.is_absolute() else split_dir / path
                if item.phonemes is not None:
                    phones = tuple(strip_stress(p) for p in item.phonemes)
                elif item.text is not None:
                    if self.phonemizer is None:
                        raise ValueError("문장 라벨을 음소로 바꾸려면 phonemizer 가 필요합니다.")
                    phones = tuple(self.phonemizer(item.text))
                else:
                    raise ValueError(f"{jp}: AihubItem 에 text 나 phonemes 중 하나는 있어야 합니다.")
                samples.append(Sample(str(path), phones, audio_duration(path), item.utt_id or path.stem,
                                      f"aihub/{self.split}"))
        return samples
