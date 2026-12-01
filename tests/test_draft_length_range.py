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
        self.assertEqual(app.text_area(key="초안입력_0").value, self.draft(490))
        app.text_area(key="초안입력_0").set_value("").run()
        self.assertEqual(app.session_state["미저장초안편집"][0], "")
        app.button(key="다시작성_0").click().run()
        self.assertFalse(app.exception)
        calls = app.session_state["테스트호출"]
        self.assertEqual([call[2] for call in calls], ["자소서 초안 작성", "자소서 초안 작성"])
        self.assertEqual(calls[1][1]["글자수기준"]["목표최소"], 490)
        self.assertEqual(calls[1][1]["글자수기준"]["목표최대"], 500)
        self.assertEqual(len(app.session_state["초안"][0]), 499)
        self.assertEqual(app.text_area(key="초안입력_0").value, self.draft(499))
        self.assertEqual(app.session_state["초안입력_0"], app.session_state["초안"][0])
        self.assertNotIn(0, app.session_state["미저장초안편집"])
        self.assertNotIn("초안편집갱신", app.session_state)

    def test_long_draft_with_one_experience_is_rejected_before_model_call(self):
        app = self.run_draft(501, [])
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["테스트호출"], [])
        self.assertEqual(app.session_state["초안"], {})
        self.assertTrue(any("경험을 2개 이상 선택해 주세요." in 오류.value for 오류 in app.error))

    def test_length_correction_stops_when_draft_reaches_the_interval(self):
        app = self.run_draft(500, [self.draft(489), self.draft(494)])
        self.assertFalse(app.exception)
        calls = app.session_state["테스트호출"]
        self.assertEqual([call[2] for call in calls], ["자소서 초안 작성", "글자 수 보정"])
        self.assertEqual(len(app.session_state["초안"][0]), 494)

    def test_under_length_after_corrections_is_reported(self):
        app = self.run_draft(500, [self.draft(470), self.draft(479), self.draft(483), self.draft(487)])
        self.assertFalse(app.exception)
        calls = app.session_state["테스트호출"]
        self.assertEqual([call[2] for call in calls],
                         ["자소서 초안 작성", "글자 수 보정", "글자 수 보정", "글자 수 보정"])
        self.assertIn("`<추론>`과 `</추론>` 태그 문자열은 글자 수에서 완전히 제외한", calls[0][0])
        self.assertIn("20자 부족", calls[1][0])
        self.assertIn("11자 부족", calls[2][0])
        self.assertIn("7자 부족", calls[3][0])
        self.assertEqual(len(app.session_state["초안"][0]), 487)
        self.assertTrue(any("487자" in message.value and "490" in message.value and "500" in message.value
                            for message in [*app.warning, *app.caption]))

    def test_best_draft_preserved_when_later_correction_drifts_further(self):
        app = self.run_draft(500, [self.draft(470), self.draft(486), self.draft(460), self.draft(515)])
        self.assertFalse(app.exception)
        calls = app.session_state["테스트호출"]
        self.assertEqual([call[2] for call in calls],
                         ["자소서 초안 작성", "글자 수 보정", "글자 수 보정", "글자 수 보정"])
        self.assertEqual(calls[2][1]["초안"], self.draft(486))
        self.assertEqual(calls[3][1]["초안"], self.draft(486))
        self.assertEqual(len(app.session_state["초안"][0]), 486)

    def test_excess_prompt_reports_exact_overage_and_trim_keeps_lower_bound(self):
        import main

        prefix = "[경험]\n"
        early_sentence = "가" * 380 + "다. "
        trailing = "나" * 105 + " " + "다" * 10
        over_draft = prefix + early_sentence + trailing
        app = self.run_draft(500, [over_draft, over_draft, over_draft, over_draft])
        self.assertFalse(app.exception)
        calls = app.session_state["테스트호출"]
        overage = len(over_draft) - 500
        self.assertIn(f"{overage}자 초과", calls[1][0])
        final_draft = app.session_state["초안"][0]
        self.assertLessEqual(len(final_draft), 500)
        self.assertGreaterEqual(len(final_draft), 490)
        self.assertTrue(main._최대_글자수_자르기("가" * 20 + "다. " + "나" * 10, 23).endswith("다."))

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
