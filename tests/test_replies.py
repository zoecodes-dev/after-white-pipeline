"""답장 접수, 위기 신호, 선택 시험. 숨은 문장은 seed에서 골라 쓴다."""
import asyncio
import json
import uuid
from pathlib import Path

import pytest

from afterwhite import replies
from afterwhite.canon import Canon
from afterwhite.embeddings import FakeEmbedder
from afterwhite.guard import VEILED, Guard, spoiler_hits
from afterwhite.ingest import ingest
from afterwhite.llm import FakeBackend
from afterwhite.persona import load_spec
from afterwhite.replies import Reply, ReplyIntake, choose, is_risky, rank_candidates

ROOT = Path(__file__).resolve().parents[1]
SEED = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
canon = Canon.from_dict(SEED)
spec = load_spec(ROOT / "seed" / "personas.json")
GATE = Guard(canon, spec)
FAN = uuid.UUID(int=1)


class Intake(ReplyIntake):
    """DB 없이: 저장한 것을 목록에 남긴다."""

    def __init__(self, fail=False):
        super().__init__(None, spec["members"])
        self.saved, self.fail = [], fail

    async def _save(self, fan_id, to_member, body, risky):
        if self.fail:
            raise ConnectionError("db down")
        self.saved.append((fan_id, to_member, body, risky))
        return len(self.saved)


def reply(n, body, fan=None):
    return Reply(n, fan or uuid.UUID(int=n), "ver", body)


def picks(selector_reply, batch, *, seq=0, recent=(), delay=0.0):
    selector = FakeBackend(selector_reply, delay=delay)
    found = asyncio.run(choose(selector, GATE, "ver", seq, batch, recent))
    return [r.reply_id for r in found], selector.calls


def test_accept_queues_the_reply_for_that_member_only():
    intake = Intake()
    assert asyncio.run(intake.accept(FAN, "ver", "오늘 힘들었어")) is None
    assert intake.queues["ver"].get_nowait() == Reply(1, FAN, "ver", "오늘 힘들었어")
    assert all(q.empty() for q in intake.queues.values())


def test_accept_limits_length_and_members():
    intake = Intake()
    asyncio.run(intake.accept(FAN, "ver", "가" * 300))
    for member, body in (("ver", "가" * 301), ("ver", ""), ("ver", "   "), ("nobody", "안녕")):
        with pytest.raises(ValueError):
            asyncio.run(intake.accept(FAN, member, body))
    assert len(intake.saved) == 1


@pytest.mark.parametrize("body", ["요즘 죽고 싶어", "자해했어", "살기 싫어", "그냥 사라지고 싶다", "살고 싶지 않아"])
def test_crisis_reply_is_stored_as_risky_and_not_queued(body):
    intake = Intake()
    notice = asyncio.run(intake.accept(FAN, "ver", body))
    assert "109" in notice
    assert intake.saved == [(FAN, "ver", body, True)] and intake.queues["ver"].empty()


@pytest.mark.parametrize("body", ["절대 사라지지 마", "웃겨 죽겠다 ㅋㅋ", "다음 주까지 살아 있자", "오늘 힘들었어",
                                  "나 이제 혼자살아", "이번엔 혼자해볼게", "사유서 쓰는 중이야"])
def test_ordinary_fan_talk_is_not_a_crisis(body):
    assert not is_risky(body)


def test_crisis_notice_survives_a_storage_failure():
    """저장에 실패해도 안내는 돌려준다. 보통 답장은 실패를 알린다(다시 보내면 됨)."""
    assert "109" in asyncio.run(Intake(fail=True).accept(FAN, "ver", "죽고 싶어"))
    with pytest.raises(ConnectionError):
        asyncio.run(Intake(fail=True).accept(FAN, "ver", "안녕"))


def test_rule_ranking_dedupes_and_puts_recently_reacted_fans_last():
    batch = [reply(1, "보고 싶었어", FAN), reply(2, "보고  싶었어!"), reply(3, "응"), reply(4, "오늘 비 왔어")]
    batch += [reply(n, f"{n}번째 안녕") for n in range(5, 14)]
    ids = [r.reply_id for r in rank_candidates(batch, [FAN])]
    assert len(ids) == 8
    assert 2 in ids and 1 not in ids      # 같은 글은 하나만. 방금 반응받은 위드 것이 밀린다
    assert 4 in ids and 3 not in ids      # 긴 글이 한 글자보다 앞
    assert [r.reply_id for r in rank_candidates(batch[:1] + batch[2:4], [FAN])] == [4, 3, 1]


def test_selector_picks_at_most_three_by_number():
    batch = [reply(n, f"안녕 {'!' * n} {n}") for n in range(1, 7)]
    ids, [(system, prompt)] = picks('{"picks": [4, 2, 4, 6, 1], "risky": []}', batch)
    ranked = [r.reply_id for r in rank_candidates(batch, ())]
    assert ids == [ranked[3], ranked[1], ranked[5]]
    for r in batch:
        assert json.dumps(r.body, ensure_ascii=False) in prompt    # 인용으로 감싼다
        assert r.body not in system


@pytest.mark.parametrize("answer", ["", "첫 번째요", '{"picks": "1"}', '{"picks": [0]}', '{"picks": [99]}',
                                    '{"picks": [true]}', '{"picks": []}'])
def test_unreadable_selection_falls_back_to_the_rule_order(answer):
    batch = [reply(n, f"안녕 {n}") for n in range(1, 6)]
    assert picks(answer, batch)[0] == [r.reply_id for r in rank_candidates(batch, ())][:3]


def test_slow_selector_falls_back_and_risky_marks_are_dropped(monkeypatch):
    batch = [reply(n, f"안녕 {n}") for n in range(1, 6)]
    ranked = [r.reply_id for r in rank_candidates(batch, ())]
    assert replies.SELECT_TIMEOUT_S == 2.0
    assert picks('{"picks": [2, 1], "risky": [1]}', batch)[0] == [ranked[1]]
    assert picks('{"picks": [], "risky": [1]}', batch)[0] == ranked[1:4]
    monkeypatch.setattr(replies, "SELECT_TIMEOUT_S", 0.01)
    assert picks('{"picks": [5]}', batch, delay=1)[0] == ranked[:3]


@pytest.mark.parametrize("risky", ['[1, 99]', '["1"]', '[1, "x"]', '"1"', "1", '["1번"]'])
def test_malformed_risky_still_drops_the_numbers_it_names(risky):
    """회귀: risky에 잘못된 값이 섞여도 위험하다고 한 답장은 방송에 올리지 않는다."""
    batch = [reply(n, f"안녕 {n}") for n in range(1, 6)]
    ranked = [r.reply_id for r in rank_candidates(batch, ())]
    assert picks(f'{{"picks": [1], "risky": {risky}}}', batch)[0] == ranked[1:4]


@pytest.mark.parametrize("seq", range(0, 9))
def test_selector_prompt_never_contains_hidden_content(seq):
    """숨은 말이 섞인 답장은 선택 모델에도, 반응 대상에도 넣지 않는다."""
    leaked = [f.statement for f in canon.hidden_from_fans(seq) if spoiler_hits(f.statement, canon, seq, "ver")]
    batch = [reply(n, s[:300]) for n, s in enumerate(leaked, 1)] + [reply(99, "오늘 뭐 해?")]
    ids, [(system, prompt)] = picks('{"picks": [1]}', batch, seq=seq)
    assert ids == [99]
    assert "별 자국" not in system + prompt and "복선" not in system + prompt
    for f in canon.hidden_from_fans(seq):
        assert f.statement not in system + prompt


def test_nothing_to_choose_calls_no_model():
    assert picks('{"picks": [1]}', []) == ([], [])


def test_next_batch_closes_on_size_or_time(monkeypatch):
    monkeypatch.setattr(replies, "BATCH_MAX", 3)
    monkeypatch.setattr(replies, "BATCH_WAIT_S", 0.02)

    async def go():
        intake = Intake()
        for n in range(4):
            await intake.accept(FAN, "ver", f"안녕 {n}")
        return [len(await intake.next_batch("ver")), len(await intake.next_batch("ver"))]

    assert asyncio.run(go()) == [3, 1]


def test_accept_writes_fan_and_reply_rows(db_url):
    import psycopg
    from psycopg_pool import AsyncConnectionPool

    async def go():
        async with await psycopg.AsyncConnection.connect(db_url, autocommit=True) as conn:
            await ingest(conn, SEED, FakeEmbedder())  # fan_replies.to_member는 entities를 참조한다
        async with AsyncConnectionPool(db_url, min_size=1, max_size=2, open=False) as pool:
            intake = ReplyIntake(pool, spec["members"])
            await intake.accept(FAN, "ver", "안녕")
            await intake.accept(FAN, "hyun", "죽고 싶어")
            return intake.queues["ver"].get_nowait()

    queued = asyncio.run(go())
    with psycopg.connect(db_url) as conn:
        stored = conn.execute("SELECT reply_id, to_member, body, risky FROM fan_replies ORDER BY 1").fetchall()
        assert conn.execute("SELECT count(*) FROM fans").fetchone() == (1,)
    assert [row[1:] for row in stored] == [("ver", "안녕", False), ("hyun", "죽고 싶어", True)]
    assert queued.reply_id == stored[0][0]


def test_dropping_every_reply_as_risky_leaves_a_trace_without_the_text(caplog):
    """답이 안 온 까닭을 찾을 수 있어야 한다. 위드의 글은 로그에 남기지 않는다."""
    batch = [reply(1, "리본 매듭? 그게 뭐야?")]
    ids, [(system, _)] = picks('{"picks": [], "risky": [1]}', batch)
    assert ids == []
    assert "위험 표시로 뺀 답장 1개" in caplog.text and "매듭" not in caplog.text
    assert "직접" in system and "물건 이름" in system


# 비밀에 가까운 말: 원문은 모델에 보내지 않되, 조용히 있지도 않는다 ------------------
def hidden_line(seq=3):
    return next(f.statement for f in canon.hidden_from_fans(seq) if spoiler_hits(f.statement, canon, seq, "ver"))


def test_a_guess_at_the_secret_is_answered_without_showing_it_to_any_model():
    """다른 말엔 답하다가 맞힌 말에만 조용하면, 침묵이 비밀을 확인해 준다."""
    from afterwhite.replies import join
    guard_ = Guard(canon, spec)
    one = asyncio.run(join(guard_, "ver", 3, [reply(1, hidden_line())]))
    assert (one.reply_id, one.body, one.veiled) == (1, VEILED, (1,))
    both = asyncio.run(join(guard_, "ver", 3, [reply(1, "나 운동 다녀왔어", FAN), reply(2, hidden_line(), FAN)]))
    assert both.body == f"나 운동 다녀왔어\n{VEILED}" and (both.parts, both.veiled) == ((1,), (2,))
    plain = asyncio.run(join(guard_, "ver", 3, [reply(1, "안녕")]))
    assert plain.body == "안녕" and plain.veiled == ()


def test_a_secret_split_over_messages_is_veiled_as_a_whole():
    from afterwhite.replies import join
    got = asyncio.run(join(Guard(canon, spec), "ver", 3, [reply(1, "별"), reply(2, "자국")]))
    assert got.body == VEILED and got.veiled == (1, 2)


def test_in_a_crowd_other_replies_come_before_a_veiled_one():
    ids, _ = picks('{"picks": [1]}', [reply(1, hidden_line()), reply(2, "안녕")], seq=3)
    assert ids == [2]
