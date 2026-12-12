import json
from html import escape

import streamlit as st
from pydantic import ValidationError

from direction import timecode
from evaluation import evaluate
from export_pdf import make_pdf
from planner import Brief, generate

st.set_page_config(page_title="Video Script Planner", page_icon="🎬", layout="wide")
st.markdown("""
<style>
.block-container {max-width:1250px; padding-top:4.5rem}
[data-testid="stForm"], [data-testid="stExpander"] {background:white; border-color:#dce4ea}
[data-testid="stForm"] {padding:1.3rem}
h1 {letter-spacing:-1.6px; font-size:2.2rem}
h3 {letter-spacing:-.6px}
.scene {background:white; border:1px solid #dce4ea; border-radius:15px;
        margin-bottom:12px; padding:20px 23px; color:#17293d; overflow-wrap:anywhere}
.scene header {display:flex; align-items:center; justify-content:space-between; gap:10px;
               padding-bottom:13px; border-bottom:1px solid #e1e7ec}
.scene strong {color:#00675f; font-size:16px; font-variant-numeric:tabular-nums}
.scene small {color:#536678; font-size:13px}
.scene label {display:block; font-size:11px; color:#536678; font-weight:700;
              letter-spacing:1.3px; margin:15px 0 5px}
.scene .voice {font-size:18px; line-height:1.55}
.scene .screen {color:#3b5469; font-size:15px; line-height:1.5}
</style>
""", unsafe_allow_html=True)
st.title("Video Script Planner")
left, right = st.columns([2, 3], gap="large")
with left:
    st.subheader("Product brief")
    engine = st.radio("Generator", ["Gemini", "Local template"], horizontal=True)
    api_key = st.text_input("Gemini API key", type="password", autocomplete="off",
                            help="Session only. The key stays out of the downloaded files.")
    if engine == "Gemini":
        st.caption("Gemini sends your brief to Google. Use fictional details.")
    else:
        st.caption("The template works offline. A key is only needed for live tests.")
    with st.form("brief"):
        name = st.text_input("Product name", "StudyTrack")
        duration = st.number_input("Duration in seconds", value=30, step=5)
        raw = st.text_area("Features · one action per line",
                           "Create a study task\nMark a task as complete", height=125)
        st.caption("1–12 actions · 5–300 seconds · At least 5 seconds per action")
        submitted = st.form_submit_button("Generate script", type="primary", use_container_width=True)
    if submitted:
        st.session_state.pop("plan", None)
        features = [item.strip() for item in raw.splitlines() if item.strip()]
        try:
            brief = Brief(product=name, seconds=duration, features=features)
            with st.spinner("Planning scenes…"):
                st.session_state.plan = generate(brief, api_key if engine == "Gemini" else None)
        except ValidationError as exc:
            for error in exc.errors():
                field = error["loc"][0] if error["loc"] else ""
                messages = {"product": "Enter a product name of 1–80 characters.",
                            "seconds": "Choose a duration between 5 and 300 seconds.",
                            "features": "Enter 1–12 features, one per line."}
                st.error(messages.get(field, error["msg"].removeprefix("Value error, ")))


def show_scene(scene):
    words = len(scene.narration.split())
    pause = max(0, scene.end - scene.start - words / 2)
    st.markdown(f"""
    <div class="scene">
      <header><strong>{timecode(scene.start)} – {timecode(scene.end)}</strong>
      <small>{escape(scene.feature_id)} &nbsp;·&nbsp; {words} words &nbsp;·&nbsp; ~{pause:g}s for actions</small></header>
      <label>VOICEOVER</label><div class="voice">{escape(scene.narration)}</div>
      <label>ON SCREEN</label><div class="screen">{escape(scene.screen)}</div>
    </div>""", unsafe_allow_html=True)


with right:
    plan = st.session_state.get("plan")
    st.subheader("Script timeline")
    if plan is None and submitted:
        st.info("Correct the product brief to generate a timeline.")
    elif plan is None:
        st.caption("StudyTrack sample · Local template · Generate to use your own brief")
        sample = Brief(product="StudyTrack", seconds=30,
                       features=["Create a study task", "Mark a task as complete"])
        display = generate(sample)
    else:
        display = plan
        st.text(f"{plan.source.product}  ·  {plan.mode}  ·  {len(plan.scenes)} scenes  ·  {plan.source.seconds}s")
        for message in plan.warnings:
            st.warning(message)
    if plan or not submitted:
        for scene in display.scenes:
            show_scene(scene)
        st.caption("Action time assumes 120 spoken words per minute. Rehearse to check pacing.")
    if plan:
        pdf, structured = st.columns(2)
        pdf.download_button("Download PDF", make_pdf(plan), "script.pdf", "application/pdf",
                            use_container_width=True, type="primary")
        structured.download_button("Download JSON", plan.model_dump_json(indent=2),
                                   "script.json", "application/json", use_container_width=True)
        with st.expander("Review source and structured output"):
            st.json(plan.model_dump())

with st.expander("Assignment tests"):
    st.write("Two Gemini demos and three input checks. A fallback counts as a failed live demo.")
    if st.button("Run five checks", disabled=not api_key.strip()):
        with st.spinner("Testing Gemini on StudyTrack and PocketLog…"):
            st.session_state.report = evaluate(api_key)
    if "report" in st.session_state:
        report = st.session_state.report
        st.table([{"Case": row["case"], "Result": row["result"], "Details": row["detail"]}
                  for row in report["cases"]])
        st.download_button("Download test report", json.dumps(report, indent=2),
                           "assignment-results-v3.1.json", "application/json")
