import io
import os
from datetime import datetime

import streamlit as st
from fpdf import FPDF
from PIL import Image, ImageDraw

try:
    from google import genai
except ImportError:
    genai = None

APP_NAME = "Tibra App"
TEXT_MODEL = "gemini-3.5-flash-lite"
IMAGE_MODEL = "gemini-3.1-flash-lite-image"


def get_api_key() -> str | None:
    if "GEMINI_API_KEY" in os.environ and os.environ["GEMINI_API_KEY"].strip():
        return os.environ["GEMINI_API_KEY"].strip()
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
        return key.strip() if key else None
    except Exception:
        return None


def init_state() -> None:
    if "xp" not in st.session_state:
        st.session_state.xp = 0
    if "nickname" not in st.session_state:
        st.session_state.nickname = "Builder"
    if "notes" not in st.session_state:
        st.session_state.notes = []
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    if "last_image" not in st.session_state:
        st.session_state.last_image = None
    if "last_pdf" not in st.session_state:
        st.session_state.last_pdf = None


def award_xp(points: int) -> None:
    st.session_state.xp += points


def level_from_xp(xp: int) -> str:
    return f"Lv.{(xp // 50) + 1}"


def ask_gemini_web(question: str, api_key: str | None) -> str:
    if genai is None:
        return "google-genai is not installed in this environment."
    if not api_key:
        return "GEMINI_API_KEY is not configured yet. Add it in your environment or Streamlit secrets."

    client = genai.Client(api_key=api_key)
    interaction = client.interactions.create(
        model=TEXT_MODEL,
        input=f"Answer concisely and clearly: {question}",
    )
    return interaction.output_text or "(No text returned)"


def build_local_fallback_png(prompt: str) -> bytes:
    pw, ph = 160, 90
    pixel_img = Image.new("RGB", (pw, ph), color=(22, 27, 46))
    pdraw = ImageDraw.Draw(pixel_img)

    # Cozy night window & stars
    pdraw.rectangle([16, 10, 52, 42], fill=(14, 18, 34), outline=(99, 179, 237))
    pdraw.line([(34, 10), (34, 42)], fill=(99, 179, 237), width=1)
    pdraw.line([(16, 26), (52, 26)], fill=(99, 179, 237), width=1)
    for sx, sy in [(22, 16), (44, 18), (26, 33), (42, 35)]:
        pdraw.point((sx, sy), fill=(250, 240, 137))

    # Warm glow pool around lamp
    pdraw.ellipse([86, 34, 146, 68], fill=(66, 52, 34))

    # Wooden desk surface
    pdraw.rectangle([0, 60, pw - 1, ph - 1], fill=(101, 67, 33))
    pdraw.line([(0, 60), (pw - 1, 60)], fill=(156, 108, 58), width=1)
    for dy in range(66, ph, 6):
        pdraw.line([(0, dy), (pw - 1, dy)], fill=(78, 50, 24), width=1)

    # Pixel-art desk lamp
    pdraw.rectangle([104, 56, 128, 60], fill=(74, 85, 104))
    pdraw.rectangle([114, 34, 118, 56], fill=(113, 128, 150))
    pdraw.polygon([(102, 34), (130, 34), (124, 22), (108, 22)], fill=(237, 137, 54))
    pdraw.rectangle([111, 34, 121, 37], fill=(254, 240, 138))

    # Little notebook on desk
    pdraw.rectangle([30, 51, 44, 60], fill=(237, 242, 247))
    pdraw.line([(33, 54), (41, 54)], fill=(66, 153, 225), width=1)
    pdraw.line([(33, 57), (39, 57)], fill=(66, 153, 225), width=1)

    img = pixel_img.resize((640, 360), resample=Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 640, 28], fill=(15, 23, 42))
    short_prompt = prompt[:68] + ("..." if len(prompt) > 68 else "")
    draw.text((10, 7), f"TIBRA PIXEL STUDIO: {short_prompt}", fill=(247, 250, 252))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_image_bytes(prompt: str, api_key: str | None) -> tuple[bytes, str]:
    if genai is not None and api_key:
        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model=IMAGE_MODEL,
                contents=prompt,
            )
            candidates = getattr(response, "candidates", None) or []
            for cand in candidates:
                content = getattr(cand, "content", None)
                parts = getattr(content, "parts", None) or []
                for part in parts:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        image = Image.open(io.BytesIO(inline.data))
                        buf = io.BytesIO()
                        image.save(buf, format="PNG")
                        award_xp(15)
                        return buf.getvalue(), "Generated with Gemini (+15 XP)"
        except Exception as exc:
            err_text = str(exc)
            if "429" in err_text or "RESOURCE_EXHAUSTED" in err_text:
                award_xp(5)
                return build_local_fallback_png(prompt), "Quota hit — generated local pixel-art fallback (+5 XP)"
            raise

    award_xp(5)
    return build_local_fallback_png(prompt), "Generated local pixel-art fallback (+5 XP)"


def create_pdf_bytes(text: str) -> bytes:
    safe_text = text.encode("latin-1", errors="replace").decode("latin-1")
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(0, 8, txt=safe_text)
    raw = pdf.output()
    return bytes(raw) if isinstance(raw, (bytes, bytearray)) else raw.encode("latin-1")


st.set_page_config(page_title=APP_NAME, page_icon="✨", layout="centered")
init_state()
api_key = get_api_key()

st.title(f"✨ {APP_NAME}")
st.caption("Browser edition with AI chat, pixel-art fallback studio, PDF generator, and XP notes.")

with st.sidebar:
    st.header("Builder Profile")
    nickname = st.text_input("Nickname", value=st.session_state.nickname)
    if nickname.strip() and nickname.strip() != st.session_state.nickname:
        st.session_state.nickname = nickname.strip()

    st.metric("XP", st.session_state.xp)
    st.metric("Level", level_from_xp(st.session_state.xp))
    if st.button("Claim Daily Spark (+5 XP)"):
        award_xp(5)
        st.rerun()

tab_ask, tab_draw, tab_pdf, tab_notes = st.tabs(["Ask AI", "Draw", "PDF Maker", "Notes"])

with tab_ask:
    st.subheader("Ask Tibra AI")
    question = st.text_input("Your question", placeholder="Give me a 2-sentence Python tip")
    if st.button("Send Question"):
        if question.strip():
            with st.spinner("Tibra AI is thinking..."):
                answer = ask_gemini_web(question.strip(), api_key)
            st.session_state.chat_history.append((question.strip(), answer))
        else:
            st.warning("Type a question first.")

    for q, a in reversed(st.session_state.chat_history):
        with st.container(border=True):
            st.markdown(f"**You:** {q}")
            st.markdown(f"**Tibra AI:** {a}")

with tab_draw:
    st.subheader("Tibra Studio")
    prompt = st.text_input("Image prompt", placeholder="a cozy pixel-art desk lamp on a wooden desk")
    if st.button("Create Image"):
        if prompt.strip():
            try:
                with st.spinner("Creating image..."):
                    img_bytes, status_msg = generate_image_bytes(prompt.strip(), api_key)
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                st.session_state.last_image = (img_bytes, f"tibra_{stamp}.png", status_msg)
                st.rerun()
            except Exception as exc:
                st.error(f"Image generation failed: {exc}")
        else:
            st.warning("Enter an image description first.")

    if st.session_state.last_image:
        img_bytes, fname, status_msg = st.session_state.last_image
        st.success(status_msg)
        st.image(img_bytes, caption=fname, use_container_width=True)
        st.download_button("Download PNG", data=img_bytes, file_name=fname, mime="image/png")

with tab_pdf:
    st.subheader("Text to PDF")
    pdf_text = st.text_area("Text to convert into a PDF", height=140, placeholder="Study plan: finish Tibra web app today.")
    if st.button("Generate PDF"):
        if pdf_text.strip():
            pdf_bytes = create_pdf_bytes(pdf_text.strip())
            award_xp(10)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            st.session_state.last_pdf = (pdf_bytes, f"tibra_note_{stamp}.pdf")
            st.rerun()
        else:
            st.warning("Enter some text first.")

    if st.session_state.last_pdf:
        pdf_bytes, pdf_name = st.session_state.last_pdf
        st.success("PDF ready (+10 XP)")
        st.download_button("Download PDF", data=pdf_bytes, file_name=pdf_name, mime="application/pdf")

with tab_notes:
    st.subheader("Quick Notes")
    new_note = st.text_input("New note", placeholder="Remember to add a README before pushing to GitHub")
    if st.button("Save Note (+5 XP)"):
        if new_note.strip():
            st.session_state.notes.append(new_note.strip())
            award_xp(5)
            st.rerun()
        else:
            st.warning("Type a note first.")

    search = st.text_input("Filter notes")
    matches = [
        (i + 1, n)
        for i, n in enumerate(st.session_state.notes)
        if not search.strip() or search.strip().lower() in n.lower()
    ]
    if matches:
        for idx, note_item in matches:
            st.write(f"**{idx}.** {note_item}")
    else:
        st.info("No notes yet.")