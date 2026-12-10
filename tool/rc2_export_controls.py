"""Apply the RC2 export controls to the validated source package.

Fail closed if any expected source anchor changes. No database mutation.
"""
from pathlib import Path
import sys

root = Path(sys.argv[1])
path = root / "lib" / "exports.dart"
s = path.read_text(encoding="utf-8")

def replace(old, new, count=1):
    global s
    if s.count(old) != count:
        raise RuntimeError(f"Export patch anchor mismatch: {old[:90]!r}")
    s = s.replace(old, new)

replace("  String richJson = '',\n}) {", "  String richJson = '',\n  bool branded = true,\n}) {")
replace("  String richJson = '',\n}) async {", "  String richJson = '',\n  bool branded = true,\n  bool watermark = true,\n  String? watermarkText,\n}) async {")
# Keep header/footer package relationships valid even when branding is disabled.
replace('xmlText(chamber)', "xmlText(branded ? chamber : '')", 2)
replace(" · Adv.Sahil.OS · </w:t>", " · </w:t>")
replace("      label(chamber, const Offset(margin, 34), 10, const Color(0xff42637c));", "      if (branded) label(chamber, const Offset(margin, 34), 10, const Color(0xff42637c));")
replace("      canvas.drawLine(\n        const Offset(margin, 60),", "      if (branded) canvas.drawLine(\n        const Offset(margin, 60),")
replace("      canvas.save();\n      canvas.translate(pageWidth / 2, pageHeight / 2);\n      canvas.rotate(-math.pi / 5);\n      label(chamber, const Offset(-190, -20), 30, const Color(0x1442637c));\n      canvas.restore();", """      if (branded && watermark) {
        canvas.save();
        canvas.translate(pageWidth / 2, pageHeight / 2);
        canvas.rotate(-math.pi / 5);
        label(watermarkText?.trim().isNotEmpty == true ? watermarkText!.trim() : chamber,
          const Offset(-190, -20), 30, const Color(0x1442637c));
        canvas.restore();
      }""")
replace("'$chamber · Adv.Sahil.OS · ", "'\u0024{branded ? '$chamber · ' : ''}")
replace("  bool busy = false;\n  String? error;", """  bool busy = false;
  bool branded = true, watermark = true;
  final watermarkController = TextEditingController();
  @override
  void dispose() {
    watermarkController.dispose();
    super.dispose();
  }
  String? error;""")
replace("        final bytes = action == 'word'", "        final word = action == 'word' || action == 'shareWord';\n        final bytes = word")
replace("                richJson: widget.richJson,\n              )\n            : await createBrandedPdf(", "                richJson: widget.richJson,\n                branded: branded,\n              )\n            : await createBrandedPdf(")
replace("                richJson: widget.richJson,\n              );", "                richJson: widget.richJson,\n                branded: branded,\n                watermark: watermark,\n                watermarkText: watermarkController.text,\n              );")
replace("        if (action == 'share') {\n          await shareExport(context, bytes, widget.title, 'pdf');", "        if (action == 'share' || action == 'shareWord') {\n          await shareExport(context, bytes, widget.title, word ? 'docx' : 'pdf');")
replace("          'Choose WhatsApp or another app and the recipient in the share menu. PDFs include your chamber watermark. Use PDF or Word to retain formatting; the text copy explicitly marks struck-out text.',", "          'Choose branding for PDF and Word exports. PDF watermark is optional. Plain text sharing retains the existing chamber attribution.',")
replace("        Wrap(\n          spacing: 8,", """        SwitchListTile(
          title: const Text('Chamber branding'),
          subtitle: const Text('Include chamber name in PDF and Word header/footer'),
          value: branded,
          onChanged: busy ? null : (value) => setState(() => branded = value),
        ),
        SwitchListTile(
          title: const Text('PDF watermark'),
          value: branded && watermark,
          onChanged: busy || !branded ? null : (value) => setState(() => watermark = value),
        ),
        if (branded && watermark)
          TextField(
            controller: watermarkController,
            enabled: !busy,
            maxLength: 60,
            decoration: const InputDecoration(
              labelText: 'Custom PDF watermark',
              hintText: 'Leave blank to use chamber name',
            ),
          ),
        Wrap(
          spacing: 8,""")
replace("              child: const Text('Save Word file'),\n            ),", """              child: const Text('Save Word file'),
            ),
            OutlinedButton(
              onPressed: busy || validationError != null ? null : () => export('shareWord'),
              child: const Text('Share Word file'),
            ),""")
path.write_text(s, encoding="utf-8")
