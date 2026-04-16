import streamlit as st
import pandas as pd
import json
import re
import google.generativeai as genai
import os
from dotenv import load_dotenv

# Load env variables
load_dotenv()

api_key = os.getenv("GOOGLE_API_KEY")

if not api_key:
    raise ValueError("❌ GOOGLE_API_KEY not found in .env file")

genai.configure(api_key=api_key)
model = genai.GenerativeModel("gemini-2.5-flash")

# 🧠 Prompt (FIXED JSON)
prompt = """
You are an expert in Gujarati land records (Satbar / 7-12 extract).

Extract the following fields:

1. Block No (બ્લોક નંબર)
2. Tenure (સત્તા પ્રકાર)
3. Old Block No (જૂનો બ્લોક નંબર)
4. Name (નધ નબરો ન ક દારો ના નામ) - extract full name (first + surname) only first name from the given list of names eg. "Pranavi Mehta"
5. Area in sq meters (કુલ ક્ષેત્રફળ)
6. Acres - convert area to acres (1 acre = 4046.86 sq meters), round to 2 decimals

Instructions:
- Translate all values into English
- Clean OCR noise
- If unsure, return null
- Return ONLY valid JSON
- Do NOT include trailing commas

Format:
{
  "Block No": "",
  "Old Block No": "",
  "Name": "",
  "Tenure": "",
  "Area": "",
  "Acre": ""
}
"""

# 🧹 Clean Gemini output
def clean_json(text):
    return re.sub(r"```json|```", "", text).strip()


# 🤖 Process one PDF
def process_pdf(pdf_bytes):
    response = model.generate_content([
        prompt,
        {"mime_type": "application/pdf", "data": pdf_bytes}
    ])

    cleaned = clean_json(response.text)

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return {"Error": "Invalid JSON", "Raw": response.text}

    return data


# 🎨 Streamlit UI
st.set_page_config(page_title="Satbar Extractor", layout="centered")

st.title("📄 Satbar to Excel Tool")
st.markdown("### Upload multiple Satbar PDFs and extract data")

uploaded_files = st.file_uploader(
    "Upload PDF files",
    type=["pdf"],
    accept_multiple_files=True
)

if uploaded_files:
    if st.button("🚀 Process All PDFs"):

        results = []
        progress = st.progress(0)

        for i, file in enumerate(uploaded_files):
            st.write(f"Processing: {file.name}")

            pdf_bytes = file.read()
            data = process_pdf(pdf_bytes)

            results.append(data)

            progress.progress((i + 1) / len(uploaded_files))

        st.success("✅ Processing Completed!")

        # 📊 Show results
        df = pd.DataFrame(results)
        st.subheader("📊 Extracted Data")
        st.dataframe(df)

        # 💾 Save Excel
        output_path = "satbar_output.xlsx"
        df.to_excel(output_path, index=False)

        # 📥 Download button
        with open(output_path, "rb") as f:
            st.download_button(
                label="📥 Download Excel",
                data=f,
                file_name="satbar_output.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )