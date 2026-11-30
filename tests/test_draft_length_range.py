import unittest

from streamlit.testing.v1 import AppTest


class DraftLengthRange(unittest.TestCase):
    @staticmethod
    def draft(length):
        prefix = "[경험]\n"
        return prefix + "가" * (length - len(prefix))

    def run_draft(self, limit, replies):
        return AppTest.from_string(
            "from unittest.mock import patch\n"
            "import main as ui\n"
            "state = ui.st.session_state\n"
            "if '테스트호출' not in state:\n"
            f"    state.문항들 = [{{'질문': '경험을 설명하세요.', '제한': {limit!r}}}]\n"
            "    state.추천 = {0: [{'제목': '행사 운영'}]}\n"
            "    state.선택 = {0: [0]}\n"
            "    state.초안 = {}\n"
            "    state.제안 = {}\n"
            "    state.초안하이라이트 = {}\n"
            "    state.공고요약 = {}\n"
            "    state.지원직무 = '운영'\n"
            "    state.테스트호출 = []\n"
            "    state.초안작성요청 = {'전체문항': True, '문항번호': None}\n"
            f"응답들 = {replies!r}\n"
            "def fake_call(작업, 자료, **kwargs):\n"
            "    응답 = 응답들[len(state.테스트호출)]\n"
            "    state.테스트호출.append((작업, 자료, kwargs['단계']))\n"
            "    return {'초안': 응답}\n"
            "with patch.object(ui, '_AI_호출', side_effect=fake_call), "
            "patch.object(ui, '_문체_프로필_불러오기', return_value=None):\n"
            "    ui._작성_화면()\n"
        ).run()

    def test_draft_at_either_bound_needs_no_length_correction(self):
        for length in (490, 500):
            with self.subTest(length=length):
                draft = self.draft(length)
                if length == 490:
                    draft = draft[:-1] + "<추론>가</추론>"
                app = self.run_draft(500, [draft])
                self.assertFalse(app.exception)
                (instruction, request, stage), = app.session_state["테스트호출"]
                self.assertEqual(stage, "자소서 초안 작성")
                self.assertEqual(request["글자수기준"]["목표최소"], 490)
                self.assertEqual(request["글자수기준"]["목표최대"], 500)
                self.assertEqual(len(app.session_state["초안"][0]), length)

    def test_regeneration_uses_the_same_target(self):
        app = self.run_draft(500, [self.draft(490), self.draft(499)])
        app.button(key="다시작성_0").click().run()
        self.assertFalse(app.exception)
        calls = app.session_state["테스트호출"]
        self.assertEqual([call[2] for call in calls], ["자소서 초안 작성", "자소서 초안 작성"])
        self.assertEqual(calls[1][1]["글자수기준"]["목표최소"], 490)
        self.assertEqual(calls[1][1]["글자수기준"]["목표최대"], 500)
        self.assertEqual(len(app.session_state["초안"][0]), 499)

    def test_length_correction_stops_when_draft_reaches_the_interval(self):
        app = self.run_draft(500, [self.draft(489), self.draft(494)])
        self.assertFalse(app.exception)
        calls = app.session_state["테스트호출"]
        self.assertEqual([call[2] for call in calls], ["자소서 초안 작성", "글자 수 보정"])
        self.assertEqual(len(app.session_state["초안"][0]), 494)

    def test_under_length_after_corrections_is_reported(self):
        app = self.run_draft(500, [self.draft(470), self.draft(479), self.draft(483)])
        self.assertFalse(app.exception)
        self.assertEqual([call[2] for call in app.session_state["테스트호출"]],
                         ["자소서 초안 작성", "글자 수 보정", "글자 수 보정"])
        self.assertEqual(len(app.session_state["초안"][0]), 483)
        self.assertTrue(any("483자" in message.value and "490" in message.value and "500" in message.value
                            for message in [*app.warning, *app.caption]))

    def test_blank_or_zero_limit_needs_no_length_target(self):
        for limit in (0, ""):
            with self.subTest(limit=limit):
                app = self.run_draft(limit, [self.draft(120)])
                self.assertFalse(app.exception)
                (_, request, stage), = app.session_state["테스트호출"]
                self.assertEqual(stage, "자소서 초안 작성")
                self.assertNotIn("목표최소", request.get("글자수기준", {}))
                self.assertNotIn("목표최대", request.get("글자수기준", {}))
                self.assertEqual(len(app.session_state["초안"][0]), 120)
