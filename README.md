# 📄 Satbar to Excel

Satbar to Excel is a tool that extracts structured data from multiple Satbar (7/12) PDF files and converts it into a clean, organized Excel sheet. It helps automate land record digitization and eliminates manual data entry.

---

## 🚀 Features

* 📂 Batch processing of multiple PDFs
* 🔍 Extracts key land record details
* 📊 Outputs structured Excel file
* ⚡ Fast and efficient
* ❌ Reduces manual errors

---

## 🧰 Tech Stack

* Python
* OCR / PDF processing libraries (like `pytesseract`, `pdfplumber`, etc.)
* Pandas for data handling
* OpenPyXL / XlsxWriter for Excel export

---

## 📥 Installation

```bash
git clone https://github.com/your-username/satbar-to-excel.git
cd satbar-to-excel
pip install -r requirements.txt
```

---

## ▶️ Usage

1. Place all Satbar PDFs inside an input folder
2. Run the script:

```bash
python main.py
```

3. The generated Excel file will be saved in the output folder

---

## 📌 Extracted Fields (Example)

* Owner Name
* Survey / Block Number
* Land Area
* Village Name
* Taluka
* District
* Other relevant Satbar details

---

## 📁 Project Structure

```
satbar-to-excel/
│── input/              # Input PDFs  
│── output/             # Generated Excel files  
│── src/                # Core extraction logic  
│── main.py             # Entry point  
│── requirements.txt  
```

---

## ⚠️ Limitations

* Accuracy depends on PDF quality (scanned vs digital)
* OCR errors may occur for low-quality or noisy documents
* Format variations in Satbar files may affect extraction

---

## 🔮 Future Improvements

* GUI interface for non-technical users
* Support for more regional formats
* Improved OCR accuracy with ML models
* Validation and error correction pipeline

---

## 🤝 Contributing

Contributions are welcome! Feel free to open issues or submit pull requests.

---
