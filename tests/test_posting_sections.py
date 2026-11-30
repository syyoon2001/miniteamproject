import unittest

from streamlit.testing.v1 import AppTest


class PostingSections(unittest.TestCase):
    def test_analysis_separates_sources_and_saves_only_editable_fields(self):
        본문 = "운영: 출고 요청 정리 및 일정 조율. 영업: 신규 거래처 발굴."
        app = AppTest.from_string(
            "import main as ui\n"
            "from unittest.mock import patch\n"
            "state = ui.st.session_state\n"
            "state.setdefault('공고URL', '')\n"
            "state.setdefault('지원직무', '')\n"
            "state.setdefault('공고요약', {})\n"
            "state.setdefault('호출', [])\n"
            "def analyze(작업, 자료, *, 지정모델, **kwargs):\n"
            "    state.호출.append((작업, 자료, 지정모델))\n"
            "    if 지정모델[0] == 'Gemini':\n"
            "        return ({'회사명': '예시 기업', '지원 직무': '운영', '주요 업무': '출고 일정 조율',"
            "                 '자격 요건': '협업 경험', '공고명': '명시 범위 외 항목', '인재상': '무시할 값'},"
            "                'Gemini', 'mock-gemini')\n"
            "    return ({'직무 개요': '출고 요청을 정리하고 일정 충돌을 해결하는 업무',"
            "             '요구 역량': '일정 조율 역량', '회사명': '무시할 값'}, 'OpenAI', 'mock-luna')\n"
            "state.setdefault('불러온주소', [])\n"
            "def fetch(주소, *, 채용기업링크=None, **kwargs):\n"
            "    state.불러온주소.append(주소)\n"
            "    if 채용기업링크 is not None:\n"
            "        채용기업링크.extend([('다른 기업', 'https://other.example.com'), "
            "                          ('예시 기업', 'https://example.com/company')])\n"
            f"        return {본문!r}\n"
            "    return '공식 인재상과 직무 소개'\n"
            "with patch.object(ui, '공고_본문_가져오기', side_effect=fetch), "
            "patch.object(ui, 'ai_요청', side_effect=analyze):\n"
            "    ui._공고_화면()\n"
        ).run()

        app.text_input(key="공고입력주소").set_value("https://example.com/posting")
        app.text_input(key="공고입력직무").set_value("운영")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.session_state["공고요약"], {})

        (공고지시, 공고자료, 공고모델), (인사이트지시, 인사이트자료, 인사이트모델) = app.session_state["호출"]
        self.assertEqual(공고모델, ("Gemini", "gemini-3.5-flash-lite"))
        self.assertEqual(인사이트모델, ("OpenAI", "gpt-6-luna"))
        self.assertEqual(app.session_state["사용모델"]["공고 분석"], "Gemini · mock-gemini")
        self.assertEqual(app.session_state["사용모델"]["직무 인사이트"], "OpenAI · mock-luna")
        for 자료 in (공고자료, 인사이트자료):
            self.assertEqual(자료["공고본문"], 본문)
            self.assertEqual(자료["지원직무"], "운영")
        self.assertIn("공고", 공고지시)
        self.assertIn("공식자료", "".join(인사이트지시.split()))
        self.assertNotIn("공식자료", 공고자료)
        self.assertEqual(
            인사이트자료["공식자료"],
            [{"URL": "https://example.com/company", "본문": "공식 인재상과 직무 소개"}],
        )
        self.assertEqual(
            app.session_state["불러온주소"],
            ["https://example.com/posting", "https://example.com/company"],
        )

        self.assertEqual(
            [제목.value for 제목 in app.subheader if 제목.value in {"채용공고", "인사이트"}],
            ["채용공고", "인사이트"],
        )
        필드 = ("회사명", "지원 직무", "주요 업무", "자격 요건", "우대 조건", "직무 개요", "요구 역량", "인재상")
        self.assertEqual([편집.label for 편집 in app.text_area], list(필드))
        self.assertEqual(next(편집 for 편집 in app.text_area if 편집.label == "회사명").value, "예시 기업")
        self.assertEqual(next(편집 for 편집 in app.text_area if 편집.label == "우대 조건").value, "")
        self.assertEqual(next(편집 for 편집 in app.text_area if 편집.label == "인재상").value, "")
        self.assertIn("일정 충돌", next(편집 for 편집 in app.text_area if 편집.label == "직무 개요").value)

        next(편집 for 편집 in app.text_area if 편집.label == "회사명").set_value("사용자가 확인한 기업")
        next(편집 for 편집 in app.text_area if 편집.label == "인재상").set_value("사용자가 확인한 인재상")
        app.run()
        self.assertEqual(app.session_state["공고요약"], {})
        app.button(key="단계저장_공고").click().run()
        self.assertFalse(app.exception)
        저장값 = app.session_state["공고요약"]
        self.assertEqual(tuple(저장값), 필드)
        self.assertEqual(저장값["회사명"], "사용자가 확인한 기업")
        self.assertEqual(저장값["인재상"], "사용자가 확인한 인재상")
        self.assertEqual(저장값["우대 조건"], "")
        self.assertNotIn("임시공고", app.session_state)

    def test_company_link_requires_job_posting_json_ld(self):
        from main import 공고_HTML_읽기

        파서 = 공고_HTML_읽기()
        파서.feed("""
            <a href="https://example.com/visible">기업 방문</a>
            <script type="application/json">
                {"@type":"JobPosting","hiringOrganization":{"name":"일반 스크립트","url":"https://example.com/json"}}
            </script>
            <script type="application/ld+json">
                {"@graph":[
                    {"@type":"Organization","name":"공고 밖 기업","url":"https://example.com/organization"},
                    {"@type":"Article","hiringOrganization":{"name":"공고 밖 기업","url":"https://example.com/article"}},
                    {"@type":["Thing","JobPosting"],"hiringOrganization":{"name":"공고 기업","url":"https://example.com/official"}}
                ]}
            </script>
        """)
        self.assertEqual(파서.채용기업링크, [("공고 기업", "https://example.com/official")])
