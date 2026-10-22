import pymupdf
t = """Omar Hassan
Email: omar.hassan@example.com
Phone: +20 100 123 4567
Date of Birth: 14 March 1996
Address: 12 Nile Street, Zamalek
City: Cairo
Country: Egypt
LinkedIn: linkedin.com/in/omarhassan

Education
BSc Computer Science, Cairo University, 2018

Experience
Software Engineer, Delta Labs, 2018-2023

Skills
Python; FastAPI; SQL; Arabic; English
"""
d = pymupdf.open(); p = d.new_page(); p.insert_text((60, 70), t, fontsize=11, lineheight=1.6); d.save("sample_cv.pdf")
