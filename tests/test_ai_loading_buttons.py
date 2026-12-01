from textwrap import dedent
import unittest

from streamlit.testing.v1 import AppTest


class AILoadingButtons(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_string(dedent("""
            from types import SimpleNamespace
            from unittest.mock import patch

            from streamlit.delta_generator import DeltaGenerator
            import main as ui

            상태 = ui.st.session_state
            상태.setdefault("흐름", [])
            상태.setdefault("버튼렌더", [])
            상태.실행차수 = 상태.get("실행차수", 0) + 1
            상태.setdefault("문항들", [{"질문": "업무 경험을 설명해 주세요."}])
            상태.setdefault("초안", {0: "[제목]\\n사용자가 편집한 본문입니다."})
            상태.setdefault("추천", {0: [{"제목": "서비스 운영"}]})
            상태.setdefault("선택", {0: [0]})
            상태.setdefault("제안", {0: {"보완할 점": "행동을 설명해 주세요."}})
            상태.setdefault("실패", False)
            원래버튼 = DeltaGenerator.button
            원래렌더 = DeltaGenerator._enqueue
            원래업로드 = ui.st.file_uploader

            def 버튼(self, 문구, *인자, **옵션):
                if 문구.endswith("중..."):
                    상태.흐름.append((문구, 옵션["disabled"], 옵션["key"]))
                return 원래버튼(self, 문구, *인자, **옵션)

            def 렌더(self, 요소, proto, *인자, **옵션):
                if 요소 == "button":
                    상태.버튼렌더.append((
                        상태.실행차수, proto.id, self._get_delta_path_str(), proto.label,
                    ))
                return 원래렌더(self, 요소, proto, *인자, **옵션)

            def 업로드(*인자, **옵션):
                if 옵션.get("key") == "문체분석파일":
                    return [SimpleNamespace(name="예시.txt")]
                return 원래업로드(*인자, **옵션)

            def 호출기록():
                요청 = 상태.로딩상태
                상태.흐름.append(("호출", 요청["작업"], 요청["문항번호"]))

            def 공고분석(*인자, **옵션):
                호출기록()
                if 상태.실패:
                    raise ValueError("모의 분석 실패")
                return {"회사명": "새 회사"}, "Gemini", "mock"

            def 프로필분석(*인자, **옵션):
                호출기록()
                return dict.fromkeys(ui.문체_분석_항목, "짧고 자연스러운 문장")

            def 초안작업(작업, 자료, JSON출력=True, **옵션):
                호출기록()
                if 옵션.get("단계") == "경험 자료 분석":
                    return {"경험들": [{"제목": "서비스 운영"}]}
                if JSON출력:
                    return {"보완할 점": "구체적으로 설명하세요."}
                return {"초안": "[새 제목]\\n새로 작성된 본문입니다."}

            with patch.object(DeltaGenerator, "button", 버튼), patch.object(
                DeltaGenerator, "_enqueue", 렌더
            ), patch.object(
                ui.st, "file_uploader", side_effect=업로드
            ), patch.object(ui, "_경험_CSV_불러오기", return_value=[]), patch.object(
                ui, "_최종자소서_JSON_불러오기", return_value=[]
            ), patch.object(ui, "_문체_프로필_불러오기", return_value=None), patch.object(
                ui, "_파일_텍스트_추출", return_value="지원서의 문체 예시입니다."
            ), patch.object(ui, "공고_본문_가져오기", return_value="모의 공고"), patch.object(
                ui, "ai_요청", side_effect=공고분석
            ), patch.object(ui, "_문체_분석", side_effect=프로필분석), patch.object(
                ui, "_AI_호출", side_effect=초안작업
            ):
                ui.main()
        """)).run()
        self.assertFalse(self.app.exception)

    def 실행_확인(self, 키, 기본문구, 작업, 문항번호, *표시):
        self.app.session_state["흐름"] = []
        self.app.session_state["버튼렌더"] = []
        self.assertEqual(self.app.button(key=키).label, 기본문구)
        self.app.button(key=키).click().run()
        self.assertFalse(self.app.exception)
        self.assertNotIn("로딩상태", self.app.session_state)
        self.assertEqual(self.app.session_state["흐름"], [*표시, ("호출", 작업, 문항번호)])
        self.assertFalse(any(버튼.label.endswith("중...") for 버튼 in self.app.button))
        for 진행문구, _, 버튼키 in 표시:
            렌더들 = [
                (차수, 식별자, 위치, 문구)
                for 차수, 식별자, 위치, 문구 in self.app.session_state["버튼렌더"]
                if 식별자.endswith(f"-{버튼키}")
            ]
            self.assertTrue(any(문구 == 진행문구 for _, _, _, 문구 in 렌더들))
            self.assertTrue(any(문구 != 진행문구 for _, _, _, 문구 in 렌더들))
            self.assertEqual(len({(식별자, 위치) for _, 식별자, 위치, _ in 렌더들}), 1, 렌더들)
            self.assertEqual(len({차수 for 차수, *_ in 렌더들}), len(렌더들))
        if 버튼 := next((항목 for 항목 in self.app.button if 항목.key == 키), None):
            self.assertEqual(버튼.label, 기본문구)
            self.assertFalse(버튼.disabled)

    def test_analysis_buttons_render_before_api_and_reset_afterward(self):
        self.app.button(key="공고분석실행").click().run()
        self.assertTrue(self.app.error)
        self.assertEqual(self.app.session_state["흐름"], [])
        self.app.text_input(key="공고입력주소").set_value("https://example.com/job")
        self.app.text_input(key="공고입력직무").set_value("서비스 운영")
        self.app.session_state["실패"] = True
        self.실행_확인("공고분석실행", "채용 공고 분석하기", "공고 분석", None,
                      ("공고 분석 중...", True, "공고분석실행"))
        self.assertIn("모의 분석 실패", self.app.error[0].value)

        next(입력 for 입력 in self.app.text_area if 입력.label == "경험 자료 직접 입력").set_value("서비스 운영 경험")
        self.실행_확인("경험분석실행", "경험 카드 초안 만들기", "경험 자료 분석", None,
                      ("초안 만드는 중...", True, "경험분석실행"))
        self.실행_확인("문체분석실행", "문체 분석하기", "문체 분석", None,
                      ("문체 분석 중...", True, "문체분석실행"))

    def test_draft_buttons_scope_loading_to_each_action(self):
        self.실행_확인("다시작성_0", "초안 재생성", "초안 재생성", 0, ("수정 중...", True, "다시작성_0"))
        self.app.button(key="초안작업_0_줄이기 / 강조").click().run()
        self.app.radio(key="수정방식_0").set_value("줄이기").run()
        self.실행_확인("수정실행_0", "수정 제안 받기", "수정 제안", 0,
                      ("수정 중...", True, "다시작성_0"), ("수정 중...", True, "수정실행_0"))
        self.실행_확인("제안반영_0", "제안 내용을 반영해 초안 다시 작성", "제안 반영", 0,
                      ("수정 중...", True, "다시작성_0"), ("수정 중...", True, "제안반영_0"))
        self.app.button(key="초안작업_0_관점별 검토").click().run()
        self.app.radio(key="검토관점_0").set_value("HR 관점").run()
        self.실행_확인("검토_0", "검토 실행", "관점별 검토", 0, ("검토 중...", True, "검토_0"))

    def test_interrupted_work_is_not_issued_again_on_external_rerun(self):
        self.app.session_state["로딩상태"] = {
            "화면": "문체", "작업": "문체 분석", "문항번호": None, "자료": {}, "실행중": True,
        }
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.session_state["흐름"], [])
        self.assertNotIn("로딩상태", self.app.session_state)
        self.assertFalse(self.app.button(key="문체분석실행").disabled)
        self.assertTrue(any("문체 분석 작업이 중단" in 알림.value for 알림 in self.app.warning))
