import json
from html import escape

import streamlit as st
from pydantic import ValidationError

from direction import timecode
from evaluation import evaluate
from export_pdf import make_pdf
from planner import Brief, generate

st.set_page_config(page_title="Video Script Planner", page_icon="🎬", layout="wide")
st.html("""
<style>
.block-container {max-width:1300px; padding:4rem 4% 3rem}
[data-testid="stAppViewContainer"] {background:#f2f5f7}
[data-testid="stHeader"] {background:transparent}
[data-testid="stForm"],[data-testid="stExpander"],.st-key-brief_panel,.scene {
 background:#fff; border:1px solid #dce4e9; border-radius:16px;
 box-shadow:0 3px 6px #102c4204, 0 8px 22px #102c4203;
}
.st-key-brief_panel {padding:22px}
.st-key-brief_panel [data-testid="stForm"] {border:none; padding:0; box-shadow:none}
.st-key-brief_panel [data-baseweb="input"],.st-key-brief_panel [data-baseweb="textarea"] {
 border:1px solid #d9e2e7; border-radius:9px;
}
.st-key-brief_panel [data-baseweb="input"]:focus-within,
.st-key-brief_panel [data-baseweb="textarea"]:focus-within {border-color:#008477}
.st-key-brief_panel [data-testid="stWidgetLabel"] p {font-weight:600; color:#23394c}
[data-testid="stFormSubmitButton"] button,[data-testid="stDownloadButton"] button {
 border-radius:9px; min-height:44px; font-weight:600;
}
.banner {display:flex; align-items:center; gap:22px; overflow:hidden; margin:0 0 10px;
 padding:26px 32px; border-radius:18px; background:linear-gradient(112deg,#0b1f34 20%,#103f4a);
 color:white; font-family:Arial,sans-serif}
.banner .play {width:54px; height:54px; flex:none; background:#66edcd;
 display:grid; place-items:center; border-radius:15px}
.play:after {content:""; border-left:18px solid #0b2537; margin-left:4px;
 border-top:12px solid transparent; border-bottom:12px solid transparent}
.banner h1 {font:700 34px/1.18 Arial,sans-serif; color:#fff; letter-spacing:-1.1px; margin:0; padding:0}
.banner .intro {font-size:15px; color:#d0e4ed; margin-top:7px}
.wave {margin-left:auto; width:29%; display:flex; align-items:center; gap:4px; justify-content:end}
.wave i {flex:1; max-width:4px; background:#65ddc6; border-radius:3px}
.section-title {font:700 21px/1.3 Arial,sans-serif; color:#10293e; letter-spacing:-.55px}
.overview {display:flex; flex-wrap:wrap; gap:8px 14px; justify-content:space-between;
 align-items:center; margin:3px 0 9px}
.overview .section-title {overflow-wrap:anywhere; max-width:100%}
.meta {color:#486176; font-size:14px}
.timeline {display:flex; gap:3px; margin:12px 0 5px; height:7px; overflow:hidden; border-radius:6px}
.timeline span {background:#078579}
.timeline span:nth-child(even) {background:#406793}
.scene {padding:20px 23px; overflow-wrap:anywhere; color:#142d42}
.scene .stamp {display:flex; align-items:center; flex-wrap:wrap; justify-content:space-between;
 gap:8px; color:#52697b; font-size:13px}
.stamp strong {font:700 15px/1.4 Consolas,monospace; color:#006f62;
 background:#e4f7f1; padding:5px 10px; border-radius:6px}
.scene .tag {font:700 11px/1.3 Arial,sans-serif; letter-spacing:1.35px;
 color:#526778; margin:16px 0 5px}
.scene .voice {font-size:18px; line-height:1.48}
.scene .screen {font-size:15px; line-height:1.5; color:#364f66}
.scene .shot {border-left:3px solid #9ec4d6; padding-left:14px; margin-top:16px}
.scene .shot .tag {margin-top:0}
@media(max-width:900px) {.wave {display:none}.banner h1 {font-size:28px}}
@media(max-width:640px) {
 .block-container {padding:3.8rem 14px 2rem}
 .banner {padding:20px 16px; gap:12px}
 .banner .play {width:38px; height:38px; border-radius:10px}
 .banner h1 {font-size:22px; letter-spacing:-.6px}
 .banner .intro {font-size:13px}
 .scene,.st-key-brief_panel {padding:16px}
 .scene .voice {font-size:16px}
}
</style>
""")

# Decorative waveform in the title area. The bar below the product name uses real scene lengths.
heights = [7, 14, 9, 21, 35, 17, 27, 43, 20, 11, 17, 34, 56, 40, 22, 32, 15,
           8, 18, 37, 25, 49, 62, 36, 28, 16, 10, 22, 44, 33, 14, 23, 9, 18, 7]
bars = "".join(f'<i style="height:{height}px"></i>' for height in heights)
st.html(f"""
<div class="banner">
  <div class="play" aria-hidden="true"></div>
  <div><h1>Video Script Planner</h1>
  <div class="intro">Plan the voiceover and screen action for each scene.</div></div>
  <div class="wave" aria-hidden="true">{bars}</div>
</div>
""")

left, right = st.columns([4, 7], gap="medium")
with left, st.container(key="brief_panel"):
    st.html('<div class="section-title">Product brief</div>')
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
    st.html(f"""
    <div class="scene">
      <div class="stamp"><strong>{timecode(scene.start)} – {timecode(scene.end)}</strong>
        <span>{escape(scene.feature_id)} &nbsp; / &nbsp; {words} words &nbsp; / &nbsp; ~{pause:g}s for actions</span>
      </div>
      <div class="tag">VOICEOVER</div>
      <div class="voice">{escape(scene.narration)}</div>
      <div class="shot"><div class="tag">ON SCREEN</div>
      <div class="screen">{escape(scene.screen)}</div></div>
    </div>""")


def show_timeline(plan, sample=False):
    words = sum(len(scene.narration.split()) for scene in plan.scenes)
    segments = "".join(f'<span style="flex:{scene.end - scene.start}"></span>'
                       for scene in plan.scenes)
    mode = "Sample · Local template" if sample else plan.mode
    count = len(plan.scenes)
    st.html(f"""
    <div class="overview">
      <div class="section-title">{escape(plan.source.product)}</div>
      <div class="meta">{escape(mode)}</div>
    </div>
    <div class="meta">Script timeline &nbsp; / &nbsp; {timecode(plan.source.seconds)}
    &nbsp; / &nbsp; {count} {"scene" if count == 1 else "scenes"} &nbsp; / &nbsp; {words} words</div>
    <div class="timeline" aria-hidden="true">{segments}</div>""")
    for note in plan.warnings:
        st.warning(note)
    for scene in plan.scenes:
        show_scene(scene)
    st.caption("Action time assumes 120 spoken words per minute. Rehearse to check pacing.")


with right:
    plan = st.session_state.get("plan")
    if plan is not None:
        show_timeline(plan)
    elif submitted:
        st.info("Correct the product brief to generate a timeline.")
    else:
        sample = Brief(product="StudyTrack", seconds=30,
                       features=["Create a study task", "Mark a task as complete"])
        show_timeline(generate(sample), sample=True)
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
