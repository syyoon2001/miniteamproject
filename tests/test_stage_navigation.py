from textwrap import dedent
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

    def test_successful_saves_advance_and_show_their_toast(self):
        app = AppTest.from_string(dedent("""
            from unittest.mock import patch
            import main as ui

            state = ui.st.session_state
            if '준비완료' not in state:
                state.준비완료 = True
                state.공고URL = 'https://example.com/posting'
                state.지원직무 = '운영'
                state.임시공고 = {
                    '주소': state.공고URL, '직무': state.지원직무, '본문': '공고 본문',
                    '결과': {'회사명': '테스트 회사'},
                }
                state.임시경험들 = [{'_id': 'card', '제목': '경험 카드'}]
                state.임시문체프로필 = {'profile': dict.fromkeys(ui.문체_분석_항목, '문체 분석 결과')}
                state.저장내역 = []

            with patch.object(ui, '_경험_CSV_불러오기', return_value=[]), patch.object(
                ui, '_최종자소서_JSON_불러오기', return_value=[]
            ), patch.object(ui, '_문체_프로필_불러오기', return_value=None), patch.object(
                ui, '_경험_CSV_저장', side_effect=lambda: state.저장내역.append('경험')
            ), patch.object(
                ui, '_문체_프로필_저장', side_effect=lambda *_: state.저장내역.append('문체')
            ), patch.object(ui, '_작성_화면'):
                ui.main()
        """)).run()
        for current, target, notice in (
            ("공고", "경험 관리", "공고 분석 결과를 저장했습니다."),
            ("경험", "문체 분석", "경험을 로컬 CSV 파일에 저장했습니다."),
            ("문체분석", "문항·추천", "문체 프로필을 저장했습니다."),
        ):
            with self.subTest(current=current):
                app.session_state["다음이동확인"] = current
                app.button(key=f"단계저장_{current}").click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.get("dialog"))
                self.assertNotIn("다음이동확인", app.session_state)
                self.assertEqual(app.session_state["main_tabs"], target)
                self.assertEqual([toast.value for toast in app.get("toast")], [notice])
        self.assertEqual(app.session_state["공고요약"]["회사명"], "테스트 회사")
        self.assertEqual(app.session_state["저장내역"], ["경험", "문체"])

    def test_final_save_opens_saved_applications_only_on_success(self):
        app = AppTest.from_string(dedent("""
            from unittest.mock import patch
            import main as ui

            state = ui.st.session_state
            if '최종저장실패' not in state:
                state.최종저장실패 = True
                state.다음탭예약 = '작성·검토'
                state.문항들 = [{'질문': '경험을 설명하세요.'}]
                state.초안 = {0: '[제목]\\n최종 답변입니다.'}

            def save():
                if state.최종저장실패:
                    raise OSError('쓰기 실패')

            with patch.object(ui, '_경험_CSV_불러오기', return_value=[]), patch.object(
                ui, '_최종자소서_JSON_불러오기', return_value=[]
            ), patch.object(ui, '_문체_프로필_불러오기', return_value=None), patch.object(
                ui, '_최종자소서_JSON_저장', side_effect=save
            ):
                ui.main()
        """)).run()
        next(버튼 for 버튼 in app.button if 버튼.label == "작성한 내용 최종 저장하기").click().run()
        self.assertEqual(app.session_state["main_tabs"], "작성·검토")
        self.assertEqual([오류.value for 오류 in app.error], ["쓰기 실패"])
        self.assertEqual(app.session_state["최종자소서들"], [])

        app.session_state["최종저장실패"] = False
        next(버튼 for 버튼 in app.button if 버튼.label == "작성한 내용 최종 저장하기").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["main_tabs"], "저장 자소서")
        self.assertEqual([알림.value for 알림 in app.get("toast")], ["최종 자기소개서를 저장했습니다."])
        self.assertEqual(len(app.session_state["최종자소서들"]), 1)

    def test_recommendation_checkbox_omits_confirmation_and_empty_separator(self):
        app = AppTest.from_string(dedent("""
            import main as ui

            state = ui.st.session_state
            state.setdefault('문항들', [{'질문': '경험을 설명하세요.'}])
            state.setdefault('추천', {0: [
                {'제목': '경험 A', '추천이유': '문항과 경험의 표현·주제가 비슷합니다.', '확인됨': False},
                {'제목': '경험 B', '추천이유': '', '확인됨': True},
                {'제목': '경험 C'},
            ]})
            state.setdefault('선택', {})
            ui._문항_화면()
        """)).run()
        self.assertFalse(app.exception)
        self.assertEqual([checkbox.label for checkbox in app.checkbox], [
            "경험 A · 문항과 경험의 표현·주제가 비슷합니다.", "경험 B", "경험 C",
        ])

    def test_long_question_requires_two_distinct_valid_experience_selections(self):
        app = AppTest.from_string(dedent("""
            import main as ui

            state = ui.st.session_state
            state.setdefault('문항들', [
                {'질문': '첫 번째 문항입니다.', '제한': 500},
                {'질문': '두 번째 문항입니다.', '제한': 501},
            ])
            state.setdefault('추천', {0: [{'제목': '선택한 경험'}]})
            state.setdefault('선택', {0: [0]})
            ui._문항_화면()
        """)).run()
        카드안내 = "글자 수 제한이 500자를 초과하는 문항은 경험을 2개 이상 선택해야 초안이 생성됩니다."
        하단안내 = "글자 수 제한이 500자를 초과하는 문항은 경험을 2개 이상 선택해 주세요."

        def 버튼_표시됨():
            return any(버튼.label == "초안 작성하기" for 버튼 in app.button)

        self.assertEqual([경고.value for 경고 in app.warning], [카드안내])
        self.assertIn(하단안내, [안내.value for 안내 in app.caption])
        self.assertFalse(버튼_표시됨())

        app.session_state["추천"][1] = [{"제목": "첫 경험"}, {"제목": "두 번째 경험"}]
        app.session_state["선택"][1] = [0, 0, -1, 2]
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual([경고.value for 경고 in app.warning], [카드안내])
        self.assertFalse(버튼_표시됨())

        app.checkbox(key="소재선택_1_1").check().run()
        self.assertFalse(app.warning)
        self.assertTrue(버튼_표시됨())
        app.checkbox(key="소재선택_1_1").uncheck().run()
        app.number_input(key="제한_1").set_value(500).run()
        self.assertFalse(app.warning)
        self.assertTrue(버튼_표시됨())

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
            ["회사명", "지원 직무", "주요 업무", "자격 요건", "우대 조건"],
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
        del app.session_state["다음탭예약"]
        self.assertEqual(app.session_state["경험들"], [])
        self.assertEqual(next(입력 for 입력 in app.text_input if 입력.label == "제목").value, "편집한 경험")

        app.button(key="단계저장_경험").click().run()
        self.assertTrue(app.error)
        self.assertNotIn("다음탭예약", app.session_state)
        self.assertNotIn("화면알림", app.session_state)
        self.assertEqual(app.session_state["경험들"], [])
        self.assertEqual(next(입력 for 입력 in app.text_input if 입력.label == "제목").value, "편집한 경험")
        app.session_state["실패"] = False
        app.button(key="단계저장_경험").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["경험들"][0]["제목"], "편집한 경험")
        self.assertNotIn("임시경험들", app.session_state)
