import streamlit as st
import pandas as pd
import json
import re
import google.generativeai as genai
import os
import fitz
import time
import logging
import io

from PIL import Image
from datetime import datetime
from dotenv import load_dotenv

# ==========================================
# LOAD ENV VARIABLES
# ==========================================
load_dotenv()

api_key = os.getenv("GOOGLE_API_KEY")

if not api_key:
    raise ValueError("❌ GOOGLE_API_KEY not found in .env file")

# ==========================================
# CONFIGURE GEMINI
# ==========================================
genai.configure(api_key=api_key)

# ==========================================
# MODEL
# ==========================================
MODEL_NAME = "gemini-2.5-flash-lite"
model = genai.GenerativeModel(MODEL_NAME)

# ==========================================
# HARD LIMITS FOR FREE TIER
# ==========================================
MAX_TOTAL_PAGES = 20
MAX_TOTAL_FILES = 20
BATCH_SIZE = 4
WAIT_BETWEEN_BATCHES = 90
WAIT_BETWEEN_REQUESTS = 8
MAX_RETRIES = 3
REQUEST_TIMEOUT = 60

# ==========================================
# LOGGING SETUP
# ==========================================
LOG_FOLDER = "logs"

if not os.path.exists(LOG_FOLDER):
    os.makedirs(LOG_FOLDER)

log_filename = (
    f"{LOG_FOLDER}/satbar_"
    f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(log_filename, encoding="utf-8"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

logger.info("=" * 80)
logger.info("SATBAR EXTRACTION STARTED")
logger.info(f"MODEL: {MODEL_NAME}")
logger.info("=" * 80)

# ==========================================
# PROMPT
# ==========================================
prompt = """
You are an expert in Gujarati land records (Satbar / 7-12 extract).

Extract the following fields:

1. Block No (બ્લોક નંબર)
2. Tenure (સત્તા પ્રકાર)
3. Old Block No (જૂનો બ્લોક નંબર)
4. Name - extract ONLY one full owner name properly
5. Area in sq meters (કુલ ક્ષેત્રફળ)
6. Acres - convert area to acres
   (1 acre = 4046.86 sq meters)

Instructions:
- Translate all values into English
- Clean OCR noise
- If unsure return null
- Return ONLY valid JSON
- Do NOT include markdown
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

# ==========================================
# CLEAN JSON RESPONSE
# ==========================================
def clean_json(text):

    cleaned = re.sub(r"```json|```", "", text).strip()

    return cleaned

# ==========================================
# PDF PAGE TO IMAGE
# ==========================================
def pdf_page_to_image(page):

    try:

        logger.info("Converting page to image")

        zoom = 1.5

        matrix = fitz.Matrix(zoom, zoom)

        pix = page.get_pixmap(matrix=matrix)

        img = Image.frombytes(
            "RGB",
            [pix.width, pix.height],
            pix.samples
        )

        max_width = 1000

        if img.width > max_width:

            ratio = max_width / img.width

            new_height = int(img.height * ratio)

            img = img.resize((max_width, new_height))

        img_bytes = io.BytesIO()

        img.save(
            img_bytes,
            format="JPEG",
            quality=45,
            optimize=True
        )

        image_data = img_bytes.getvalue()

        logger.info(
            f"Compressed image size: "
            f"{round(len(image_data) / 1024, 2)} KB"
        )

        return image_data

    except Exception as e:

        logger.error(f"IMAGE CONVERSION FAILED | {str(e)}")

        return None

# ==========================================
# SPLIT PDF INTO PAGES
# ==========================================
def split_pdf_pages(pdf_bytes, filename="Unknown"):

    try:

        doc = fitz.open(stream=pdf_bytes, filetype="pdf")

        logger.info(f"Opened PDF: {filename}")
        logger.info(f"Total Pages: {len(doc)}")

        pages = []

        for page_num in range(len(doc)):

            if len(pages) >= MAX_TOTAL_PAGES:
                logger.warning(
                    f"MAX PAGE LIMIT REACHED ({MAX_TOTAL_PAGES})"
                )
                break

            try:

                page = doc.load_page(page_num)

                image_bytes = pdf_page_to_image(page)

                if image_bytes is None:
                    continue

                pages.append({
                    "page_number": page_num + 1,
                    "image_bytes": image_bytes
                })

                logger.info(
                    f"Prepared Page {page_num + 1}"
                )

            except Exception as page_error:

                logger.error(
                    f"PAGE FAILED | "
                    f"{filename} | "
                    f"Page {page_num + 1} | "
                    f"{str(page_error)}"
                )

        doc.close()

        return pages

    except Exception as e:

        logger.error(
            f"PDF SPLIT FAILED | {filename} | {str(e)}"
        )

        return []

# ==========================================
# PROCESS SINGLE PAGE
# ==========================================
def process_page(
    image_bytes,
    file_name,
    page_number,
    retries=MAX_RETRIES
):

    for attempt in range(retries):

        try:

            logger.info(
                f"PROCESSING | "
                f"{file_name} | "
                f"Page {page_number} | "
                f"Attempt {attempt + 1}"
            )

            start_time = time.time()

            response = model.generate_content([
                prompt,
                {
                    "mime_type": "image/jpeg",
                    "data": image_bytes
                }
            ])

            duration = round(time.time() - start_time, 2)

            logger.info(
                f"Gemini response received in {duration}s"
            )

            if not response.text:
                raise Exception("Empty Gemini response")

            cleaned = clean_json(response.text)

            data = json.loads(cleaned)

            return data

        except json.JSONDecodeError as e:

            logger.error(
                f"JSON ERROR | {file_name} | "
                f"Page {page_number}"
            )

            logger.error(str(e))

        except Exception as e:

            error_message = str(e)

            logger.error(
                f"PROCESSING FAILED | "
                f"{file_name} | "
                f"Page {page_number}"
            )

            logger.error(error_message)

            # ======================================
            # RATE LIMIT HANDLING
            # ======================================
            if (
                "429" in error_message
                or "RESOURCE_EXHAUSTED" in error_message
                or "quota" in error_message.lower()
            ):

                wait_time = 120

                logger.warning(
                    f"RATE LIMIT HIT | Waiting {wait_time}s"
                )

                time.sleep(wait_time)

            else:

                wait_time = 20

                logger.warning(
                    f"GENERAL ERROR | Waiting {wait_time}s"
                )

                time.sleep(wait_time)

    return {
        "Block No": None,
        "Old Block No": None,
        "Name": None,
        "Tenure": None,
        "Area": None,
        "Acre": None,
        "Error": "Processing Failed"
    }

# ==========================================
# STREAMLIT UI
# ==========================================
st.set_page_config(
    page_title="Satbar Extractor",
    layout="wide"
)

st.title("📄 Multi Satbar Extractor")

st.markdown(f"""
### Features

✅ Multi-page PDF support  
✅ Multiple Satbars in one PDF  
✅ Free-tier optimized  
✅ Automatic retries  
✅ Logging system  
✅ Excel export  

### Free Tier Limits

- Max Files: {MAX_TOTAL_FILES}
- Max Pages: {MAX_TOTAL_PAGES}
- Batch Size: {BATCH_SIZE}
""")

uploaded_files = st.file_uploader(
    "Upload PDF Files",
    type=["pdf"],
    accept_multiple_files=True
)

# ==========================================
# MAIN PROCESSING
# ==========================================
if uploaded_files:

    if len(uploaded_files) > MAX_TOTAL_FILES:

        st.warning(
            f"⚠️ Only first {MAX_TOTAL_FILES} files will be processed"
        )

        uploaded_files = uploaded_files[:MAX_TOTAL_FILES]

    st.info(f"📂 {len(uploaded_files)} files uploaded")

    if st.button("🚀 Process PDFs"):

        results = []

        total_pages = 0

        # ======================================
        # COUNT PAGES
        # ======================================
        for file in uploaded_files:

            try:

                pdf_bytes = file.read()

                doc = fitz.open(
                    stream=pdf_bytes,
                    filetype="pdf"
                )

                remaining_pages = (
                    MAX_TOTAL_PAGES - total_pages
                )

                if remaining_pages <= 0:
                    break

                pages_to_add = min(
                    len(doc),
                    remaining_pages
                )

                total_pages += pages_to_add

                doc.close()

                file.seek(0)

            except Exception as e:

                logger.error(
                    f"PAGE COUNT FAILED | {file.name}"
                )

                logger.error(str(e))

        if total_pages == 0:

            st.error("❌ No valid pages found")
            st.stop()

        st.info(
            f"📄 Processing only first {total_pages} pages"
        )

        processed = 0
        batch_counter = 0

        progress = st.progress(0)

        stop_processing = False

        # ======================================
        # PROCESS FILES
        # ======================================
        for file in uploaded_files:

            if stop_processing:
                break

            st.write(f"📂 Processing: {file.name}")

            logger.info("=" * 80)
            logger.info(f"STARTING FILE: {file.name}")
            logger.info("=" * 80)

            try:

                pdf_bytes = file.read()

                pages = split_pdf_pages(
                    pdf_bytes,
                    filename=file.name
                )

                for page in pages:

                    if processed >= MAX_TOTAL_PAGES:

                        logger.warning(
                            "MAX PAGE LIMIT REACHED"
                        )

                        stop_processing = True
                        break

                    page_number = page["page_number"]

                    st.write(f"➡️ Page {page_number}")

                    data = process_page(
                        page["image_bytes"],
                        file.name,
                        page_number
                    )

                    data["File Name"] = file.name
                    data["Page Number"] = page_number

                    results.append(data)

                    processed += 1
                    batch_counter += 1

                    progress.progress(
                        processed / total_pages
                    )

                    logger.info(
                        f"COMPLETED {processed}/{total_pages}"
                    )

                    # ==================================
                    # REQUEST WAIT
                    # ==================================
                    logger.info(
                        f"WAITING {WAIT_BETWEEN_REQUESTS}s"
                    )

                    time.sleep(WAIT_BETWEEN_REQUESTS)

                    # ==================================
                    # BATCH WAIT
                    # ==================================
                    if batch_counter >= BATCH_SIZE:

                        st.warning(
                            f"⏳ Cooling down for "
                            f"{WAIT_BETWEEN_BATCHES}s"
                        )

                        logger.warning(
                            f"COOLDOWN STARTED | "
                            f"{WAIT_BETWEEN_BATCHES}s"
                        )

                        time.sleep(WAIT_BETWEEN_BATCHES)

                        batch_counter = 0

            except Exception as e:

                logger.error(
                    f"FILE FAILED | {file.name}"
                )

                logger.error(str(e))

        # ======================================
        # FINAL RESULTS
        # ======================================
        logger.info("=" * 80)
        logger.info("PROCESSING COMPLETED")
        logger.info(f"TOTAL RESULTS: {len(results)}")
        logger.info("=" * 80)

        if len(results) == 0:

            st.error("❌ No results extracted")
            st.stop()

        df = pd.DataFrame(results)

        st.success("✅ Processing Completed")

        st.subheader("📊 Extracted Data")

        st.dataframe(df)

        # ======================================
        # SAVE EXCEL
        # ======================================
        output_path = "satbar_output.xlsx"

        try:

            df.to_excel(output_path, index=False)

            logger.info(
                f"EXCEL SAVED: {output_path}"
            )

        except Exception as e:

            logger.error("EXCEL SAVE FAILED")
            logger.error(str(e))

        # ======================================
        # DOWNLOAD EXCEL
        # ======================================
        with open(output_path, "rb") as f:

            st.download_button(
                label="📥 Download Excel",
                data=f,
                file_name="satbar_output.xlsx",
                mime=(
                    "application/"
                    "vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet"
                )
            )

        # ======================================
        # DOWNLOAD LOGS
        # ======================================
        st.info(f"📝 Logs saved at:\n{log_filename}")

        with open(log_filename, "rb") as log_file:

            st.download_button(
                label="📥 Download Logs",
                data=log_file,
                file_name=os.path.basename(log_filename),
                mime="text/plain"
            )

        logger.info("APP FINISHED")
