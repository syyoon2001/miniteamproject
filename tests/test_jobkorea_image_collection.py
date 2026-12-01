import json
import unittest
from email.message import Message
from io import BytesIO
from random import Random
from textwrap import dedent
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image
from streamlit.testing.v1 import AppTest

import main


공고주소 = "https://www.jobkorea.co.kr/Recruit/GI_Read/12345"
상세주소 = "https://www.jobkorea.co.kr/Recruit/Detail/12345"
추가주소 = "https://www.jobkorea.co.kr/Recruit/Content/12345"
본문사진 = "https://cdn.example.com/apply/full-terms.png"
본문 = "웹 서비스 운영을 담당하며 고객 요청을 분석하고 내부 협업을 통해 개선합니다. " * 5


def 응답(주소, 본문바이트, 형식):
    헤더 = Message()
    헤더["Content-Type"] = 형식
    헤더["Content-Length"] = str(len(본문바이트))
    결과 = BytesIO(본문바이트)
    결과.headers = 헤더
    결과.geturl = lambda: 주소
    return 결과


def 공고사진(종자):
    내용 = Random(종자).randbytes(160 * 240 * 3)
    버퍼 = BytesIO()
    with Image.frombytes("RGB", (160, 240), 내용) as 이미지:
        이미지.save(버퍼, format="PNG")
    결과 = 버퍼.getvalue()
    assert len(결과) > 10_240
    return 결과


class JobKoreaImageCollection(unittest.TestCase):
    def test_merges_at_most_two_same_site_detail_frames_and_filters_decorations(self):
        문서들 = {
            공고주소: (
                f"<main><p>{본문}</p><img src='/images/site-logo.png'>"
                "<img src='/img/other-content.png'>"
                "<img src='/img/banner.png'><img src='/img/icon-salary.png'>"
                "<img src='/img/spacer.gif'><img src='/img/decor.svg'>"
                "<img width='1' height='1' src='/pixel.png'>"
                "<iframe src='/Recruit/Detail/12345'></iframe><iframe src='/Recruit/Content/12345'></iframe>"
                "<iframe src='/Recruit/View/third'></iframe>"
                "<iframe src='https://tracker.example.com/Recruit/Detail/12345'></iframe>"
                "<iframe src='http://www.jobkorea.co.kr/Recruit/Detail/http'></iframe>"
                "<iframe src='/analytics/widget'></iframe></main>"
            ),
            상세주소: f"<article><p>업무 상세 문구</p><img data-src='{본문사진}'></article>",
            추가주소: "<main><p>지원 조건 상세</p><img data-original='extra.webp'></main>",
        }
        다운로드 = Mock(side_effect=lambda 요청, **_: 응답(
            요청.full_url, 문서들[요청.full_url].encode(), "text/html; charset=utf-8",
        ))

        with patch.object(main, "_공고_URL_검증", side_effect=lambda 주소: 주소) as 검증, patch.object(
            main, "build_opener", return_value=SimpleNamespace(open=다운로드),
        ):
            텍스트, 링크들 = main.공고_본문_가져오기(공고주소, 이미지URL포함=True)

        self.assertIn("업무 상세 문구", 텍스트)
        self.assertIn("지원 조건 상세", 텍스트)
        self.assertEqual(
            링크들,
            [본문사진, "https://www.jobkorea.co.kr/Recruit/Content/extra.webp",
             "https://www.jobkorea.co.kr/img/other-content.png"],
        )
        self.assertEqual([호출.args[0].full_url for 호출 in 다운로드.call_args_list], [공고주소, 상세주소, 추가주소])
        for 주소 in 문서들:
            검증.assert_any_call(주소)

    def test_image_fetch_enforces_url_validation_size_mime_and_four_images(self):
        후보 = [f"https://cdn.example.com/photo/{번호}" for 번호 in range(8)]
        원본들 = [공고사진(번호) for 번호 in range(5)]
        문서들 = {
            후보[0]: (b"x" * 512, "image/png"),
            후보[1]: (원본들[0], "image/gif"),
            후보[2]: ((원본들[0] + b"x" * (4 * 1024 * 1024)), "image/png"),
            **{주소: (원본, "image/png") for 주소, 원본 in zip(후보[3:], 원본들)},
        }
        다운로드 = Mock(side_effect=lambda 요청, **_: 응답(요청.full_url, *문서들[요청.full_url]))

        with patch.object(main, "_공고_URL_검증", side_effect=lambda 주소: 주소) as 검증, patch.object(
            main, "build_opener", return_value=SimpleNamespace(open=다운로드),
        ):
            이미지들 = main._공고_이미지_가져오기(후보)

        self.assertEqual(이미지들, [(원본, "image/png") for 원본 in 원본들[:4]])
        self.assertEqual(다운로드.call_count, 7)
        for 주소 in 후보[3:7]:
            검증.assert_any_call(주소)

    def test_finds_jobkorea_detail_frame_in_json_escaped_hydration_script(self):
        상세경로 = "/Recruit/GI_Read_Comt_Ifrm?Gno=12345&Page=1"
        프레임주소 = "https://www.jobkorea.co.kr" + 상세경로
        프레임속성 = json.dumps({"src": 상세경로}).replace("&", r"\u0026")
        삽입데이터 = json.dumps([1, "2:" + 프레임속성])
        문서들 = {
            공고주소: f"<title>예시 채용공고</title><script>self.__next_f.push({삽입데이터})</script>",
            프레임주소: f"<main><p>{본문}</p><img src='{본문사진}'></main>",
        }
        다운로드 = Mock(side_effect=lambda 요청, **_: 응답(
            요청.full_url, 문서들[요청.full_url].encode(), "text/html; charset=utf-8",
        ))

        with patch.object(main, "_공고_URL_검증", side_effect=lambda 주소: 주소), patch.object(
            main, "build_opener", return_value=SimpleNamespace(open=다운로드),
        ):
            텍스트, 링크들 = main.공고_본문_가져오기(공고주소, 이미지URL포함=True)

        self.assertIn(본문.strip(), 텍스트)
        self.assertEqual(링크들, [본문사진])
        self.assertEqual([호출.args[0].full_url for 호출 in 다운로드.call_args_list], [공고주소, 프레임주소])

    def test_ui_clears_previous_analysis_before_sending_image_to_gemini(self):
        self.화면_검증(가져오기실패=False)

    def test_ui_does_not_keep_previous_temporary_results_on_failure(self):
        self.화면_검증(가져오기실패=True)

    def 화면_검증(self, *, 가져오기실패):
        응답JSON = json.dumps({
            "회사명": "새 이미지 공고",
            "주요 업무": "요강 이미지 업무",
            "직무 개요": "[핵심 역할]\n한마디로, 서비스 운영을 책임지는 역할",
            "요구 역량": "Technical (도구/기술): 공고 미기재",
            "인재상": "[한 줄 인재상]\n한마디로, 주도적인 인재",
        }, ensure_ascii=False)
        화면 = AppTest.from_string(dedent(f"""\
            from types import SimpleNamespace
            from unittest.mock import patch
            import main as ui

            상태 = ui.st.session_state
            if '검증준비' not in 상태:
                상태.검증준비 = True
                상태.공고URL = {공고주소!r}
                상태.지원직무 = '웹 서비스 운영'
                상태.공고요약 = {{'회사명': '기존 저장 회사'}}
                상태.임시공고 = {{'주소': {공고주소!r}, '직무': '웹 서비스 운영', '본문': '이전 본문',
                               '결과': {{'회사명': '이전 임시 회사'}}}}
                상태.모델요청 = []
                상태.분석시작때_임시있음 = []

            def 공고읽기(주소, **옵션):
                상태.분석시작때_임시있음.append('임시공고' in 상태)
                if {가져오기실패!r}:
                    raise ValueError('본문 읽기 실패')
                return ('원본 링크: ' + 주소, [{본문사진!r}])

            def 이미지전송(**옵션):
                프롬프트, 이미지 = 옵션['contents']
                상태.모델요청.append((옵션['model'], 프롬프트, 이미지.inline_data.mime_type, 이미지.inline_data.data))
                return SimpleNamespace(text={응답JSON!r}, model_version='gemini-test')

            with patch.object(ui, '공고_본문_가져오기', side_effect=공고읽기), patch.object(
                ui, '_공고_이미지_가져오기', return_value=[(b'photo bytes', 'image/png')],
            ), patch.object(ui, '환경설정_읽기', return_value={{'GEMINI_API_KEY': 'mock'}}), patch(
                'google.genai.Client'
            ) as gemini, patch.object(ui.st, 'text_area', wraps=ui.st.text_area) as 편집창:
                gemini.return_value.models.generate_content.side_effect = 이미지전송
                ui._공고_화면()
                상태.편집창높이 = {{호출.kwargs['key']: 호출.kwargs['height'] for 호출 in 편집창.call_args_list}}
        """)).run()
        self.assertFalse(화면.exception)
        self.assertEqual(화면.text_area(key="공고편집_회사명").value, "이전 임시 회사")
        next(버튼 for 버튼 in 화면.button if 버튼.label == "채용 공고 분석하기").click().run()
        self.assertFalse(화면.exception)
        self.assertEqual(화면.session_state["분석시작때_임시있음"], [False])
        self.assertEqual(화면.session_state["공고요약"], {"회사명": "기존 저장 회사"})
        if 가져오기실패:
            self.assertNotIn("임시공고", 화면.session_state)
            self.assertFalse(화면.session_state["모델요청"])
            self.assertTrue(any("본문 읽기 실패" in 오류.value for 오류 in 화면.error))
            self.assertFalse(any(필드.value == "이전 임시 회사" for 필드 in 화면.text_area))
        else:
            self.assertFalse(화면.error)
            모델, 프롬프트, 마임, 이미지 = 화면.session_state["모델요청"][0]
            self.assertEqual(모델, "gemini-3.5-flash-lite")
            self.assertIn("웹 서비스 운영", 프롬프트)
            self.assertIn("이미지 내 텍스트", 프롬프트)
            for 항목 in (*main.공고분석_필드, "공고 미기재", "[해결 과제 및 어필 포인트]", "[행동 특성]"):
                self.assertIn(항목, 프롬프트)
            self.assertEqual((마임, 이미지), ("image/png", b"photo bytes"))
            self.assertEqual(화면.text_area(key="공고편집_주요 업무").value, "요강 이미지 업무")
            self.assertIn("한마디로, 서비스 운영을 책임지는 역할", 화면.text_area(key="공고편집_직무 개요").value)
            self.assertIn("#### 1) 채용 공고", [항목.value for 항목 in 화면.markdown])
            self.assertIn("#### 2) 인사이트", [항목.value for 항목 in 화면.markdown])
            self.assertEqual(화면.session_state["편집창높이"], {
                f"공고편집_{키}": 높이 for 필드들, 높이 in ((main.채용공고_필드, 90), (main.인사이트_필드, 180))
                for 키 in 필드들
            })
            self.assertEqual(tuple(화면.session_state["임시공고"]["결과"]), main.공고분석_필드)

    def test_legacy_five_field_posting_summary_loads_insight_fields_safely(self):
        화면 = AppTest.from_string(dedent(f"""\
            import main as ui

            상태 = ui.st.session_state
            if '초기화' not in 상태:
                상태.초기화 = True
                상태.공고URL = {공고주소!r}
                상태.지원직무 = '웹 서비스 운영'
                상태.공고요약 = {{
                    '회사명': '기존 회사', '지원 직무': '웹 서비스 운영',
                    '주요 업무': '서비스 운영', '자격 요건': '경력 무관', '우대 조건': '',
                }}
            ui._공고_화면()
        """)).run()
        self.assertFalse(화면.exception)
        self.assertEqual(화면.text_area(key="공고편집_회사명").value, "기존 회사")
        for 키 in ("직무 개요", "요구 역량", "인재상"):
            self.assertEqual(화면.text_area(key=f"공고편집_{키}").value, "")
        self.assertTrue(화면.button(key="단계저장_공고").disabled)

        화면.text_area(key="공고편집_직무 개요").set_value("직접 추가한 직무 개요").run()
        self.assertFalse(화면.button(key="단계저장_공고").disabled)
        화면.button(key="단계다음_공고").click().run()
        self.assertEqual(len(화면.get("dialog")), 1)
        화면.button(key="계속편집_공고").click().run()
        화면.button(key="단계저장_공고").click().run()
        self.assertFalse(화면.exception)
        self.assertEqual(tuple(화면.session_state["공고요약"]), main.공고분석_필드)
        self.assertEqual(화면.session_state["공고요약"]["직무 개요"], "직접 추가한 직무 개요")
        self.assertEqual(화면.session_state["공고요약"]["요구 역량"], "")
        self.assertEqual(화면.session_state["공고요약"]["인재상"], "")

    def test_recommendation_uses_saved_insights_for_embeddings_and_word_matching(self):
        질문 = "관련 경험을 알려 주세요."
        카드들 = [{"제목": "장애 대응", "행동": "원인 분석"}, {"제목": "행사 진행"}]
        요약 = {"직무 개요": "장애 대응", "요구 역량": "원인 분석", "인재상": "협업"}
        with patch.object(main, "_모델_기록"), patch.object(main, "환경설정_읽기", return_value={
            "OPENAI_API_KEY": "mock", "EMBEDDING_MODEL": "mock-embedding",
        }), patch("openai.OpenAI") as api:
            요청 = api.return_value.embeddings.create
            요청.return_value.data = [SimpleNamespace(embedding=벡터) for 벡터 in ([1, 0], [1, 0], [0, 1])]
            추천 = main.경험_추천(질문, 카드들, 공고요약=요약)
            self.assertEqual(요청.call_args.kwargs["input"][0], "\n\n".join([질문, *요약.values()]))
            self.assertEqual(추천[0]["제목"], "장애 대응")

            요청.side_effect = RuntimeError("모의 임베딩 실패")
            추천 = main.경험_추천(질문, 카드들, 공고요약=요약)
            self.assertEqual(추천[0]["제목"], "장애 대응")
            self.assertEqual(추천[0]["추천점수"], 4)
            main.경험_추천(질문, 카드들, 공고요약={"주요 업무": "기존 필드"})
            self.assertEqual(요청.call_args.kwargs["input"][0], 질문)
