import main as ui
import streamlit as st

ui._경험_CSV_불러오기 = lambda: []
ui._최종자소서_JSON_불러오기 = lambda: []
ui._문체_프로필_불러오기 = lambda path: None

if "테마검증" not in st.session_state:
    ui._상태_초기화()
    st.session_state.테마검증 = True
    st.session_state.추천 = {0: [{"제목": "테마 확인용 경험", "추천이유": "샘플", "확인됨": True}]}
    st.session_state.선택 = {0: [0]}
ui.main()
