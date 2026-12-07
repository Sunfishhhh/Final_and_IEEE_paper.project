# IEEE Paper Files

- `Suatin_TUPM-26-1180_IEEE_Paper.docx` — editable two-column IEEE-style Word document.
- `Suatin_TUPM-26-1180_IEEE_Paper.pdf` — six-page PDF export.
- `build_ieee_paper.py` — rebuilds the Word document from the current analysis outputs and the supplied template-preview images.
- `pipeline_architecture.png` — architecture figure used in the paper.
- `ui_screenshots/` — static previews rendered from the Jinja templates and current analysis outputs.

## Regenerate the Word document

From the project root:

```powershell
python -m pip install -r paper/requirements-paper.txt
python paper/build_ieee_paper.py
```

Open the generated DOCX in Microsoft Word and export it as PDF. LibreOffice can also be used with its `--headless --convert-to pdf` option.

## Important verification note

The dashboard and authentication images are static template previews rendered from the application's Jinja templates, not screenshots captured from a live Flask session. The Flask integration tests are included in `tests/test_app.py` but must be run locally after installing the main `requirements.txt`. Before final submission, run the app, verify registration/sign-in/sign-out and protected routes, play and pause both data animations, and replace the template previews with live browser screenshots if your instructor expects runtime captures.

The document uses an A4, two-column IEEE conference-style layout and follows the section structure in the professor's project guidelines. It is not a copy of the official IEEE Word template. If the instructor strictly requires the original template file, transfer the content into the current IEEE A4 Word template before submission: https://www.ieee.org/content/dam/ieee-org/ieee/web/org/conferences/conference-template-a4.docx. Do not change the template's preset margins or column widths.
