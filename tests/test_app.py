"""App workstream: the UI must start and render a result without errors."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py")


def test_app_runs_without_exceptions():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert len(at.metric) >= 4


def test_taste_tab_renders_and_runs_rounds(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert [t.label for t in at.tabs] == ["Blend designer", "Taste-test loop"]
    for _ in range(2):
        at.button(key="simulate_round").click().run()
        assert not at.exception
    assert len(at.session_state["taste_history"]) == 6
    assert len(at.session_state["taste_proposals"]) == 3


def test_brief_box_drives_the_template(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.text_area(key="brief_text").input("cheap uji for nursery kids, under 10 bob a cup, no soy").run()
    assert not at.exception
    assert len(at.metric) >= 4
    assert any("Complementary" in i.value for i in at.sidebar.info)
