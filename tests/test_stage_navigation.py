import unittest

from streamlit.testing.v1 import AppTest


class StageNavigation(unittest.TestCase):
    def test_empty_steps_advance_through_the_three_tabs(self):
        app = AppTest.from_string(
            "from unittest.mock import patch\n"
            "import main as ui\n"
            "with patch.object(ui, '_경험_CSV_불러오기', return_value=[]), "
            "patch.object(ui, '_최종자소서_JSON_불러오기', return_value=[]), patch.object(ui, '_작성_화면'):\n"
            "    ui.main()\n"
        ).run()
        self.assertEqual([탭.label for 탭 in app.tabs][:3], ["공고 분석", "경험 관리", "문체 분석"])
        for current, target in (("공고", "경험 관리"), ("경험", "문체 분석"), ("문체분석", "문항·추천")):
            app.button(key=f"단계다음_{current}").click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.get("dialog"))
            self.assertEqual(app.session_state["main_tabs"], target)

    def test_posting_analysis_and_navigation_keep_saved_context_separate(self):
        app = AppTest.from_string(
            "from unittest.mock import patch\n"
            "import main as ui\n"
            "state = ui.st.session_state\n"
            "state.setdefault('공고URL', '')\n"
            "state.setdefault('지원직무', '')\n"
            "state.setdefault('공고요약', {})\n"
            "with patch.object(ui, '공고_본문_가져오기', return_value='공고 원문'), "
            "patch.object(ui, 'ai_요청', return_value=({'회사명': '테스트 회사', '우대 조건': '[확인 필요]', '공고명': '제외'}, 'mock', 'model')):\n"
            "    ui._공고_화면()\n"
        ).run()
        app.button(key="단계다음_공고").click().run()
        self.assertEqual(app.session_state["다음탭예약"], "경험 관리")
        self.assertFalse(app.get("dialog"))
        del app.session_state["다음탭예약"]

        app.text_input(key="공고입력주소").set_value("https://example.com/posting")
        app.text_input(key="공고입력직무").set_value("운영")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["공고요약"], {})
        self.assertEqual(app.session_state["공고URL"], "")
        self.assertEqual(
            [항목.label for 항목 in app.text_area],
            ["회사명", "지원 직무", "주요 업무", "자격 요건", "우대 조건", "직무 개요", "요구 역량", "인재상"],
        )
        self.assertEqual(app.text_area(key="공고편집_우대 조건").value, "")
        app.text_area(key="공고편집_회사명").set_value("편집한 회사")
        app.button(key="단계다음_공고").click().run()
        dialogs = app.get("dialog")
        self.assertEqual(len(dialogs), 1)
        self.assertEqual(
            [message.value for message in dialogs[0].get("markdown")],
            ["저장하지 않은 변경 사항이 있습니다. 저장 없이 다음 단계로 이동할까요?"],
        )
        self.assertFalse(app.warning)
        self.assertNotIn("다음탭예약", app.session_state)
        app.button(key="계속편집_공고").click().run()
        self.assertFalse(app.get("dialog"))
        self.assertNotIn("다음탭예약", app.session_state)
        self.assertEqual(app.text_area(key="공고편집_회사명").value, "편집한 회사")
        app.button(key="단계다음_공고").click().run()
        app.button(key="저장없이이동_공고").click().run()
        self.assertFalse(app.get("dialog"))
        self.assertEqual(app.session_state["다음탭예약"], "경험 관리")
        self.assertEqual(app.session_state["공고요약"], {})
        app.button(key="단계저장_공고").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["공고요약"], {
            "회사명": "편집한 회사", "지원 직무": "", "주요 업무": "", "자격 요건": "", "우대 조건": "",
            "직무 개요": "", "요구 역량": "", "인재상": "",
        })
        self.assertEqual(app.session_state["공고URL"], "https://example.com/posting")
        self.assertNotIn("임시공고", app.session_state)

    def test_experience_save_failure_keeps_card_and_edits_for_retry(self):
        app = AppTest.from_string(
            "from unittest.mock import patch\n"
            "import main as ui\n"
            "state = ui.st.session_state\n"
            "state.setdefault('실패', True)\n"
            "state.setdefault('경험들', [])\n"
            "def save():\n"
            "    if state.실패: raise OSError('쓰기 실패')\n"
            "with patch.object(ui, '_경험_CSV_저장', side_effect=save), "
            "patch.object(ui, '_AI_호출', return_value={'경험들': [{'제목': '경험 초안'}]}):\n"
            "    ui._경험_화면()\n"
        ).run()
        app.text_area[0].set_value("직접 입력한 경험")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["경험들"], [])
        next(입력 for 입력 in app.text_input if 입력.label == "제목").set_value("편집한 경험")
        app.button(key="단계다음_경험").click().run()
        self.assertEqual(len(app.get("dialog")), 1)
        app.button(key="저장없이이동_경험").click().run()
        self.assertFalse(app.get("dialog"))
        self.assertEqual(app.session_state["다음탭예약"], "문체 분석")
        self.assertEqual(app.session_state["경험들"], [])
        self.assertEqual(next(입력 for 입력 in app.text_input if 입력.label == "제목").value, "편집한 경험")

        app.button(key="단계저장_경험").click().run()
        self.assertTrue(app.error)
        self.assertEqual(app.session_state["경험들"], [])
        self.assertEqual(next(입력 for 입력 in app.text_input if 입력.label == "제목").value, "편집한 경험")
        app.session_state["실패"] = False
        app.button(key="단계저장_경험").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["경험들"][0]["제목"], "편집한 경험")
        self.assertNotIn("임시경험들", app.session_state)
