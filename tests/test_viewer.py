"""시청 화면. GET /는 HTML 한 장이고, 방송형(위드는 자기 답장과 멤버 반응만 본다)을 지킨다."""
import re

from fastapi.testclient import TestClient

from test_server import SEED, app_for

MEMBERS = {e["entity_id"]: e for e in SEED["entities"] if e["kind"] == "member"}


def page():
    response = TestClient(app_for()).get("/")   # with 없이: 수명 주기(DB)를 돌리지 않는다
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/html")
    return response.text


def test_page_connects_to_stream_and_replies_only():
    html = page()
    assert 'new EventSource("/stream")' in html
    assert len(re.findall(r"fetch\(", html)) == 1 and 'fetch("/replies"' in html


def test_page_lets_the_fan_pick_each_of_five_members():
    html = page()
    assert len(MEMBERS) == 5
    for member_id, member in MEMBERS.items():
        assert f'value="{member_id}"' in html and member["name"] in html


def test_page_uses_the_canon_palette():   # 바탕은 흰색. 멤버 색과 글자색만 정본을 따른다
    html = page().lower()
    for color in ["#141B33", *(m["attrs"]["color"] for m in MEMBERS.values())]:
        assert color.lower() in html


def test_latency_display_is_off_by_default():
    assert re.search(r'id="latency"[^>]*\bhidden\b', page())


def test_page_has_no_angel_imagery_and_no_production_terms():
    html = page()
    assert "<img" not in html and not any(w in html for w in ("날개", "후광", "production", "제작"))


def test_chat_app_is_titled_hwit():   # 그룹 이름이 아니라 멤버들이 사는 세계 이름
    html = page()
    assert "<title>HWIT 흐윗</title>" in html and "<header><b>HWIT 흐윗</b>" in html
    assert "AFTER WHITE" not in html


def test_each_member_has_their_own_room_kept_over_a_reload():
    html = page()
    assert 'getElementById("to").addEventListener("change"' in html   # 고른 멤버의 방으로 바뀐다
    assert "sessionStorage" in html                                   # 새로고침해도 남고, 탭을 닫으면 비워진다
