# test_ocr.py
"""Quick smoke test for Tesseract OCR via pytesseract."""
import sys

try:
    from PIL import Image
    import pytesseract
except ImportError:
    print("ERROR: Install Pillow and pytesseract first:")
    print("  pip install pillow pytesseract")
    sys.exit(1)

IMG_PATH = "test.png.png"  # actual filename in the project root

try:
    text = pytesseract.image_to_string(Image.open(IMG_PATH))
    print("Extracted text:")
    print(text)
except FileNotFoundError:
    print(f"ERROR: Image file '{IMG_PATH}' not found.")
    print("Place a test image in the same directory as this script.")
    sys.exit(1)
except pytesseract.TesseractNotFoundError:
    print("ERROR: Tesseract OCR engine not found.")
    print("Install from: https://github.com/tesseract-ocr/tesseract")
    sys.exit(1)
