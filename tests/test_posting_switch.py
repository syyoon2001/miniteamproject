import unittest

from streamlit.testing.v1 import AppTest


A_URL = "https://example.com/a"
B_URL = "https://example.com/b"
A_BODY = "A사의 운영 공고입니다. 창고의 재고를 확인합니다."
B_BODY = "B사의 개발 공고입니다. 서비스 화면을 구현합니다."


class PostingSwitch(unittest.TestCase):
    def make_app(self, *, failure=None):
        return AppTest.from_string(
            "import main as ui\n"
            "from unittest.mock import patch\n"
            "state = ui.st.session_state\n"
            "state.setdefault('공고URL', '')\n"
            "state.setdefault('지원직무', '')\n"
            "state.setdefault('공고요약', {})\n"
            "state.setdefault('요청주소', [])\n"
            "state.setdefault('모델호출', [])\n"
            f"bodies = {{{A_URL!r}: {A_BODY!r}, {B_URL!r}: {B_BODY!r}}}\n"
            "def fetch(url, **kwargs):\n"
            "    state.요청주소.append(url)\n"
            f"    if url == {B_URL!r} and {failure!r} == 'fetch':\n"
            "        raise ValueError('B사 공고 본문을 읽을 수 없습니다.')\n"
            "    return bodies[url]\n"
            "def analyze(작업, 자료, *, 지정모델, **kwargs):\n"
            "    state.모델호출.append((지정모델, dict(자료)))\n"
            f"    is_b = 자료['원본URL'] == {B_URL!r}\n"
            f"    if is_b and {failure!r} == 'model':\n"
            "        raise RuntimeError('B사 추출 실패')\n"
            "    if '공식자료' in 자료:\n"
            "        return {'직무 개요': 'B사 개발' if is_b else 'A사 운영'}, *지정모델\n"
            "    return {\n"
            "        '회사명': 'B사' if is_b else 'A사',\n"
            "        '지원 직무': '개발' if is_b else '운영',\n"
            "        '주요 업무': '화면 구현' if is_b else '재고 확인',\n"
            "        '자격 요건': '', '우대 조건': '',\n"
            "    }, *지정모델\n"
            "with patch.object(ui, '공고_본문_가져오기', side_effect=fetch), "
            "patch.object(ui, 'ai_요청', side_effect=analyze):\n"
            "    ui._공고_화면()\n"
        ).run()

    def submit(self, app, url, role):
        app.text_input(key="공고입력주소").set_value(url)
        app.text_input(key="공고입력직무").set_value(role)
        next(button for button in app.button if button.label == "채용 공고 분석하기").click().run()
        self.assertFalse(app.exception)

    def field(self, app, label):
        return next(field for field in app.text_area if field.label == label)

    def test_reanalysis_updates_request_and_replaces_old_widget_values(self):
        app = self.make_app()
        self.submit(app, A_URL, "운영")
        a_editor_key = self.field(app, "회사명").key
        self.field(app, "회사명").set_value("직접 편집한 A사").run()
        self.assertEqual(self.field(app, "회사명").value, "직접 편집한 A사")
        self.submit(app, B_URL, "개발")

        self.assertFalse(app.error)
        self.assertEqual(app.session_state["요청주소"], [A_URL, B_URL])
        self.assertEqual(
            [(자료["원본URL"], 자료["공고본문"], 자료["지원직무"]) for _, 자료 in app.session_state["모델호출"]],
            [(A_URL, A_BODY, "운영")] * 2 + [(B_URL, B_BODY, "개발")] * 2,
        )
        self.assertNotEqual(self.field(app, "회사명").key, a_editor_key)
        self.assertEqual(self.field(app, "회사명").value, "B사")
        self.assertEqual(self.field(app, "주요 업무").value, "화면 구현")
        self.assertEqual(self.field(app, "직무 개요").value, "B사 개발")
        self.assertEqual(app.session_state["공고요약"], {})
        app.button(key="단계저장_공고").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["공고URL"], B_URL)
        self.assertEqual(app.session_state["공고본문"], B_BODY)
        self.assertEqual(app.session_state["공고요약"]["회사명"], "B사")

    def test_failed_reanalysis_never_renders_a_as_b_or_overwrites_saved_a(self):
        for failure in ("fetch", "model"):
            with self.subTest(failure=failure):
                app = self.make_app(failure=failure)
                self.submit(app, A_URL, "운영")
                app.button(key="단계저장_공고").click().run()
                저장본 = dict(app.session_state["공고요약"])
                self.submit(app, B_URL, "개발")

                self.assertEqual(app.session_state["요청주소"], [A_URL, B_URL])
                self.assertTrue(any(error.value.startswith("공고 분석 실패") for error in app.error))
                self.assertFalse(any(field.label == "회사명" for field in app.text_area))
                self.assertTrue(app.button(key="단계저장_공고").disabled)
                self.assertEqual(app.session_state["공고URL"], A_URL)
                self.assertEqual(app.session_state["공고본문"], A_BODY)
                self.assertEqual(app.session_state["공고요약"], 저장본)
                if failure == "model":
                    model_calls = app.session_state["모델호출"]
                    self.assertEqual(
                        [(자료["원본URL"], 자료["공고본문"], 자료["지원직무"]) for _, 자료 in model_calls[-2:]],
                        [(B_URL, B_BODY, "개발")] * 2,
                    )
