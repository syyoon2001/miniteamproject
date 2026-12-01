import unittest

from streamlit.testing.v1 import AppTest


class DraftReviewPanel(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_string(
            "from unittest.mock import patch\n"
            "import main as ui\n"
            "state = ui.st.session_state\n"
            "if '테스트준비' not in state:\n"
            "    state.테스트준비 = True\n"
            "    state.문항들 = [{'질문': '첫 번째 줄\\n두 번째 줄 <업무> ' + '가' * 100, '제한': ''},"
            "                     {'질문': '다른 문항의 질문', '제한': ''}]\n"
            "    state.초안 = {0: '[제목]\\n초안 본문입니다.', 1: '[제목]\\n별도 초안입니다.'}\n"
            "    state.추천 = {0: [{'제목': '행사 운영'}]}\n"
            "    state.선택 = {0: [0]}\n"
            "    state.제안 = {}\n"
            "    state.초안하이라이트 = {}\n"
            "    state.공고요약 = {}\n"
            "    state.지원직무 = '운영'\n"
            "    state.테스트호출 = []\n"
            "def fake_call(작업, 자료, JSON출력=True, **kwargs):\n"
            "    state.테스트호출.append((자료, kwargs))\n"
            "    return {'수정 제안 내용': '본문에 행동을 추가하세요.'} if JSON출력 else {'초안': '[수정]\\n새로 작성했습니다.'}\n"
            "def fake_regenerate(indices):\n"
            "    state.재생성대상 = indices\n"
            "with patch.object(ui, '_AI_호출', side_effect=fake_call), "
            "patch.object(ui, '_문항별_초안_생성', side_effect=fake_regenerate), "
            "patch.object(ui, '_문체_프로필_불러오기', return_value=None):\n"
            "    ui._작성_화면()\n"
        ).run()
        self.assertFalse(self.app.exception)

    def test_question_only_appears_in_dropdown_with_overflow_styling(self):
        선택기 = self.app.selectbox(key="검토대상문항")
        self.assertEqual(선택기.label, "대상 문항")
        self.assertEqual(선택기.options[0], "문항 1: 첫 번째 줄 두 번째 줄 <업무> " + "가" * 100)
        html = "".join(item.proto.body for item in self.app.get("html"))
        self.assertIn('.st-key-draft-review-options [data-testid="stSelectbox"] input', html)
        self.assertIn("text-overflow: ellipsis", html)
        self.assertNotIn('aria-label="선택한 문항"', html)
        self.assertFalse(self.app.radio)
        self.assertEqual([item.label for item in self.app.button][:3], ["초안 재생성", "관점별 검토", "줄이기 / 강조"])
        self.assertFalse(self.app.expander)
        self.app.button(key="다시작성_0").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.session_state["재생성대상"], [0])

    def test_regeneration_requires_two_selected_experiences_over_500_characters(self):
        self.app.session_state["문항들"][0]["질문"] += " (최대 501자)"
        self.app.session_state["추천"][0].append({"제목": "두 번째 경험"})
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertTrue(self.app.button(key="다시작성_0").disabled)
        self.assertTrue(any("경험을 2개 이상 선택해 주세요." in 안내.value for 안내 in self.app.caption))
        self.assertNotIn("재생성대상", self.app.session_state)

        self.app.session_state["선택"][0].append(1)
        self.app.run()
        self.assertFalse(self.app.button(key="다시작성_0").disabled)
        self.app.button(key="다시작성_0").click().run()
        self.assertEqual(self.app.session_state["재생성대상"], [0])

    def test_review_and_apply_use_current_edit_and_show_one_suggestion(self):
        self.app.button(key="초안작업_0_관점별 검토").click().run()
        self.assertEqual(list(self.app.radio[0].options), ["HR 관점", "실무자 관점", "문항 충족과 근거 확인"])
        self.assertTrue(self.app.button(key="검토_0").disabled)
        self.app.radio[0].set_value("실무자 관점").run()
        self.assertEqual(self.app.session_state["테스트호출"], [])
        self.app.text_area(key="초안입력_0").set_value("검토 전에 수정했습니다.")
        self.app.button(key="검토_0").click().run()
        self.assertFalse(self.app.exception)
        self.assertFalse(self.app.radio)
        (자료, 설정), = self.app.session_state["테스트호출"]
        self.assertEqual(자료["초안"], "검토 전에 수정했습니다.")
        self.assertEqual(자료["관점"], "실무자 관점")
        self.assertEqual(설정["단계"], "초안 관점 검토")
        self.assertEqual([item.value for item in self.app.markdown].count("#### 수정 제안 내용"), 1)
        self.assertEqual([item.value for item in self.app.markdown].count("본문에 행동을 추가하세요."), 1)

        self.app.text_area(key="초안입력_0").set_value("적용 전에 다시 수정했습니다.")
        self.app.button(key="제안반영_0").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.session_state["테스트호출"][-1][0]["기존초안"], "적용 전에 다시 수정했습니다.")
        self.assertEqual(self.app.text_area(key="초안입력_0").value, "[수정]\n새로 작성했습니다.")

    def test_shortening_confirmation_uses_current_edit(self):
        self.app.button(key="초안작업_0_줄이기 / 강조").click().run()
        self.assertEqual(list(self.app.radio[0].options), ["줄이기", "강조"])
        self.assertTrue(self.app.button(key="수정실행_0").disabled)
        self.app.radio[0].set_value("강조").run()
        self.assertEqual(self.app.session_state["테스트호출"], [])
        self.app.text_area(key="초안입력_0").set_value("저장할 편집본입니다.")
        self.app.button(key="수정실행_0").click().run()
        self.assertFalse(self.app.exception)
        (자료, 설정), = self.app.session_state["테스트호출"]
        self.assertEqual((자료["작업"], 자료["초안"]), ("강조", "저장할 편집본입니다."))
        self.assertIn("gpt-6.1-terra", 설정["지정모델"])

    def test_save_and_discard_direct_edits(self):
        def edit_actions():
            return [button.label for button in self.app.button if button.label in ("저장", "변경사항 폐기")]

        원본 = self.app.session_state["초안"][0]
        self.assertEqual(edit_actions(), [])
        self.app.text_area(key="초안입력_0").set_value("저장할 편집본입니다.").run()
        self.assertEqual(edit_actions(), ["저장", "변경사항 폐기"])
        self.assertEqual(self.app.session_state["초안"][0], 원본)
        self.app.button(key="초안편집저장_0").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.session_state["초안"][0], "저장할 편집본입니다.")
        self.assertEqual(self.app.text_area(key="초안입력_0").value, "저장할 편집본입니다.")
        self.assertEqual(edit_actions(), [])

        self.app.text_area(key="초안입력_0").set_value("폐기할 편집본입니다.").run()
        self.assertEqual(edit_actions(), ["저장", "변경사항 폐기"])
        self.app.button(key="초안편집폐기_0").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.session_state["초안"][0], "저장할 편집본입니다.")
        self.assertEqual(self.app.text_area(key="초안입력_0").value, "저장할 편집본입니다.")
        self.assertEqual(edit_actions(), [])

    def test_existing_empty_editor_loads_draft_from_detailed_result(self):
        self.app.session_state["초안"].pop(0)
        self.app.session_state["초안입력_0"] = ""
        self.app.run()
        self.assertEqual(self.app.text_area(key="초안입력_0").value, "")

        본문 = "[상세 결과]\n상세 결과에 저장된 본문입니다."
        self.app.session_state["초안상세"] = {0: {"초안": {"본문": 본문}}}
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.text_area(key="초안입력_0").value, 본문)
        self.assertFalse(any(버튼.key == "초안편집저장_0" for 버튼 in self.app.button))

    def test_deliberately_cleared_detailed_draft_stays_empty_until_discard(self):
        본문 = self.app.session_state["초안"].pop(0)
        self.app.session_state["초안상세"] = {0: {"초안": 본문}}
        self.app.text_area(key="초안입력_0").set_value("").run()
        self.assertEqual(self.app.session_state["미저장초안편집"][0], "")
        self.assertEqual(self.app.text_area(key="초안입력_0").value, "")

        self.app.selectbox(key="검토대상문항").select(1).run()
        self.app.selectbox(key="검토대상문항").select(0).run()
        self.assertEqual(self.app.text_area(key="초안입력_0").value, "")
        self.app.button(key="초안편집폐기_0").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.text_area(key="초안입력_0").value, 본문)

    def test_changing_questions_keeps_unsaved_edits_separate(self):
        self.app.text_area(key="초안입력_0").set_value("첫 문항의 임시 편집본입니다.").run()
        self.app.selectbox[0].set_value(1).run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.text_area(key="초안입력_1").value, "[제목]\n별도 초안입니다.")
        self.app.selectbox[0].set_value(0).run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.text_area(key="초안입력_0").value, "첫 문항의 임시 편집본입니다.")
        self.assertEqual(self.app.session_state["초안"][0], "[제목]\n초안 본문입니다.")
