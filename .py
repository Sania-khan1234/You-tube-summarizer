"""
YouTube Video Summarizer (Streamlit + Groq)
-------------------------------------------
Paste a YouTube link -> get Overview, Summary, Key Points and Conclusion.

The Groq API key is read from Streamlit secrets (never written in the code).
If no secret is found, you can paste the key in the sidebar instead.

Run with:  streamlit run app.py
"""

import re

import streamlit as st
from groq import Groq
from youtube_transcript_api import YouTubeTranscriptApi

# ---------------------------------------------------------------------------
# The prompt that tells Groq how to write the summary
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are an expert video analyst. You will receive the transcript of a YouTube video.
Write a clear, accurate summary using ONLY the information in the transcript.

Use exactly this format:

## Overview
2-3 sentences: what the video is about, who it is for, and its main purpose.

## Summary
One clear paragraph (5-7 sentences) covering the main ideas in the order they appear.

## Key Points
- 5-8 bullet points. Each one is a single, specific takeaway (include names, numbers or steps when the video gives them).

## Conclusion
2-3 sentences: the final message or what the viewer should remember or do.

Rules:
- Use simple, plain language.
- Do not invent facts or add outside information.
- Ignore filler, ads, sponsor messages and "like and subscribe" requests.
- If the transcript is unclear, say so instead of guessing.
"""

# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------
st.set_page_config(page_title="YouTube Summarizer", page_icon="🎬", layout="centered")
st.title("🎬 YouTube Video Summarizer")
st.write("Paste a YouTube link and get an overview, summary, key points and conclusion.")

# ---------------------------------------------------------------------------
# Sidebar: configuration
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Configuration")

    # 1) Try to load the key from Streamlit secrets first
    try:
        api_key = st.secrets["GROQ_API_KEY"]
    except Exception:
        api_key = ""

    if api_key:
        st.success("API key loaded from secrets ✅")
    else:
        # 2) Fallback: paste it here (only kept in memory while the app runs)
        api_key = st.text_input(
            "Enter your Groq API key",
            type="password",
            help="Get a free key at https://console.groq.com/keys",
        )

    model = st.selectbox(
        "Model",
        ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
        help="70b = better quality. 8b = faster, with higher free limits.",
    )


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------
def get_video_id(url: str):
    """Pull the 11-character video ID out of a YouTube link."""
    match = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", url)
    return match.group(1) if match else None


def get_transcript(video_id: str) -> str:
    """Download the captions and join them into one long string."""
    try:
        fetched = YouTubeTranscriptApi().fetch(video_id)  # newer library versions
        return " ".join(snippet.text for snippet in fetched)
    except AttributeError:
        data = YouTubeTranscriptApi.get_transcript(video_id)  # older versions
        return " ".join(item["text"] for item in data)


def ask_groq(client: Groq, model: str, text: str, system: str = SYSTEM_PROMPT) -> str:
    """Send text to Groq and return the answer."""
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": text},
        ],
        temperature=0.3,
    )
    return response.choices[0].message.content


def summarize(client: Groq, model: str, transcript: str) -> str:
    """Summarize the transcript. Long videos are turned into notes first."""
    if len(transcript) > 9000:
        pieces = [transcript[i : i + 9000] for i in range(0, len(transcript), 9000)]
        notes = []
        bar = st.progress(0, text="Reading a long video in parts...")
        for i, piece in enumerate(pieces):
            notes.append(
                ask_groq(
                    client,
                    model,
                    piece,
                    system="Write detailed notes on this part of a video transcript.",
                )
            )
            bar.progress((i + 1) / len(pieces), text=f"Finished part {i + 1} of {len(pieces)}")
        bar.empty()
        transcript = "\n\n".join(notes)

    return ask_groq(client, model, "Transcript:\n" + transcript)


# ---------------------------------------------------------------------------
# Main app
# ---------------------------------------------------------------------------
url = st.text_input("YouTube link", placeholder="https://www.youtube.com/watch?v=...")

if st.button("Summarize", type="primary"):
    if not api_key:
        st.warning("Please add your Groq API key (secrets file or sidebar).")
    elif not url:
        st.warning("Please paste a YouTube link.")
    else:
        video_id = get_video_id(url)
        if not video_id:
            st.error("That doesn't look like a valid YouTube link.")
        else:
            st.video(url)
            try:
                with st.spinner("Getting the transcript..."):
                    transcript = get_transcript(video_id)

                with st.spinner("Writing the summary..."):
                    client = Groq(api_key=api_key)
                    summary = summarize(client, model, transcript)

                st.markdown(summary)

                st.download_button("⬇️ Download summary", summary, file_name="summary.md")

                with st.expander("Show full transcript"):
                    st.write(transcript)

            except Exception as e:
                msg = str(e)
                if "401" in msg or "invalid_api_key" in msg.lower():
                    st.error("Your Groq API key looks invalid. Please check it.")
                elif "429" in msg or "rate" in msg.lower():
                    st.error("Groq's free limit was reached. Wait a minute or use the 8b model.")
                elif "transcript" in msg.lower() or "subtitles" in msg.lower():
                    st.error("No transcript available for this video (captions may be off).")
                else:
                    st.error(f"Something went wrong: {msg}")
