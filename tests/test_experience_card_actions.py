import unittest

from streamlit.testing.v1 import AppTest


class ExperienceCardActions(unittest.TestCase):
    def start_app(self):
        return AppTest.from_string(
            "from unittest.mock import patch\n"
            "import main as ui\n"
            "state = ui.st.session_state\n"
            "state.setdefault('경험들', ["
            "{'_id': 'keep', '제목': '보관 카드', '회사명': '예시사', '확인됨': False, "
            "'기간': '[확인 필요]', '출처': '예전 자료', '확인필요': '예전 메모'}, "
            "{'_id': 'remove', '제목': '삭제할 카드', '회사명': '예시사', '확인됨': False}])\n"
            "state.setdefault('저장호출', [])\n"
            "def save():\n"
            "    state.저장호출.append([dict(card) for card in state.경험들])\n"
            "with patch.object(ui, '_경험_CSV_저장', side_effect=save), "
            "patch.object(ui, '_AI_호출', return_value={'경험들': [{'제목': '새 카드 하나'}, "
            "{'제목': '새 카드 둘', '기간': '[확인 필요]', '출처': '첨부 파일', '확인필요': '추가 확인'}]}):\n"
            "    ui._경험_화면()\n"
        ).run()

    def test_confirm_and_delete_saved_cards_are_staged_until_save(self):
        app = self.start_app()
        self.assertFalse(app.exception)
        self.assertFalse(app.checkbox)
        self.assertFalse(any(항목.label in {"출처", "검토할 정보"} for 항목 in [*app.text_input, *app.text_area]))
        self.assertEqual(app.text_input(key="보관_keep_기간").value, "")
        self.assertFalse(any("확인됨" in 항목.label or "확인 필요" in 항목.label for 항목 in app.expander))
        for 식별자 in ("keep", "remove"):
            self.assertEqual(app.button(key=f"경험확인_보관_{식별자}").label, "확인")
            self.assertEqual(app.button(key=f"경험삭제_보관_{식별자}").label, "삭제")

        app.session_state["경험카드_보관_keep"] = True
        app.session_state["경험카드_보관_remove"] = True
        app.run()
        self.assertTrue(next(카드 for 카드 in app.expander if 카드.label == "보관 카드").proto.expanded)
        app.text_input(key="보관_keep_제목").set_value("편집한 제목")
        app.button(key="경험확인_보관_keep").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.text_input(key="보관_keep_제목").value, "편집한 제목")
        self.assertFalse(next(카드 for 카드 in app.expander if 카드.label == "편집한 제목").proto.expanded)
        self.assertTrue(next(카드 for 카드 in app.expander if 카드.label == "삭제할 카드").proto.expanded)
        self.assertTrue(next(카드 for 카드 in app.expander if 카드.label.startswith("예시사 ·")).proto.expanded)
        self.assertEqual(app.session_state["경험들"][0]["제목"], "보관 카드")
        self.assertFalse(app.session_state["경험들"][0]["확인됨"])
        self.assertEqual(app.session_state["저장호출"], [])

        app.button(key="경험삭제_보관_remove").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(any(항목.key == "보관_remove_제목" for 항목 in app.text_input))
        self.assertEqual(app.text_input(key="보관_keep_제목").value, "편집한 제목")
        self.assertEqual(len(app.session_state["경험들"]), 2)
        self.assertEqual(app.session_state["저장호출"], [])

        app.button(key="단계저장_경험").click().run()
        self.assertFalse(app.exception)
        경험들 = app.session_state["경험들"]
        self.assertEqual([(카드["_id"], 카드["제목"], 카드["확인됨"]) for 카드 in 경험들],
                         [("keep", "편집한 제목", True)])
        self.assertEqual(app.session_state["저장호출"], [경험들])

    def test_extracted_cards_keep_neighbor_edits_when_one_is_deleted(self):
        app = self.start_app()
        app.text_area[0].set_value("경험 내용을 입력합니다.")
        next(항목 for 항목 in app.button if 항목.label == "경험 카드 초안 만들기").click().run()
        self.assertFalse(app.exception)
        하나 = next(항목 for 항목 in app.text_input if 항목.value == "새 카드 하나")
        둘 = next(항목 for 항목 in app.text_input if 항목.value == "새 카드 둘")
        하나접두어 = 하나.key.removesuffix("_제목")
        둘접두어 = 둘.key.removesuffix("_제목")
        self.assertEqual(app.text_input(key=f"{둘접두어}_기간").value, "")
        self.assertFalse(any(항목.label in {"출처", "검토할 정보"} for 항목 in [*app.text_input, *app.text_area]))
        self.assertEqual(app.button(key=f"경험확인_{둘접두어}").label, "확인")
        self.assertEqual(app.button(key=f"경험삭제_{하나접두어}").label, "삭제")

        둘.set_value("수정한 새 카드")
        app.button(key=f"경험삭제_{하나접두어}").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(any(항목.key == 하나.key for 항목 in app.text_input))
        self.assertEqual(app.text_input(key=둘.key).value, "수정한 새 카드")
        self.assertTrue(next(카드 for 카드 in app.expander if 카드.label.startswith("경험 1:")).proto.expanded)
        app.button(key=f"경험확인_{둘접두어}").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(next(카드 for 카드 in app.expander if 카드.label == "경험 1: 수정한 새 카드").proto.expanded)
        self.assertEqual(len(app.session_state["경험들"]), 2)
        self.assertEqual(app.session_state["저장호출"], [])

        app.button(key="단계저장_경험").click().run()
        self.assertFalse(app.exception)
        경험들 = app.session_state["경험들"]
        self.assertEqual([카드["제목"] for 카드 in 경험들], ["보관 카드", "삭제할 카드", "수정한 새 카드"])
        self.assertTrue(경험들[-1]["확인됨"])
        self.assertEqual(app.session_state["저장호출"], [경험들])
