from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select

from app.db.models import Evaluation, Sentence, User
from app.db.session import get_engine, get_sessionmaker
from tests.conftest import SAMPLE_WAV

ALEMBIC_INI = SAMPLE_WAV.parents[2] / "alembic.ini"


def _alembic_cfg() -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.attributes["configure_logger"] = False
    return cfg  # URL 은 env.py 가 DATABASE_URL(테스트용 sqlite)에서 읽는다


def test_migration_upgrade_and_downgrade():
    cfg = _alembic_cfg()
    command.upgrade(cfg, "head")
    tables = set(inspect(get_engine()).get_table_names())
    assert {"users", "sentences", "evaluations"} <= tables

    command.downgrade(cfg, "base")
    get_engine().dispose()
    assert not {"users", "sentences", "evaluations"} & set(inspect(get_engine()).get_table_names())


def test_migration_matches_models():
    """모델을 바꾸고 마이그레이션을 빠뜨리면 실패한다."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from app.db.base import Base

    command.upgrade(_alembic_cfg(), "head")
    with get_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_crud_and_cascade():
    command.upgrade(_alembic_cfg(), "head")
    with get_sessionmaker()() as s:
        user = User(nickname="tester")
        sentence = Sentence(user=user, text="I really like it.")
        s.add(Evaluation(
            user=user, sentence=sentence, text=sentence.text, status="ok", score=78.5,
            phoneme_results=[{"word": "I", "phonemes": [{"expected": "AY", "heard": "AY"}]}],
            model_backend="fake",
        ))
        s.commit()

        ev = s.scalars(select(Evaluation)).one()
        assert ev.created_at is not None
        assert ev.phoneme_results[0]["phonemes"][0]["expected"] == "AY"

        # 문장을 지워도 평가 기록은 남고 sentence_id 만 null
        s.delete(sentence)
        s.commit()
        s.expire_all()
        assert s.scalars(select(Evaluation)).one().sentence_id is None

        # 사용자를 지우면 기록도 삭제
        s.delete(s.get(User, user.id))
        s.commit()
        assert s.scalars(select(Evaluation)).all() == []
