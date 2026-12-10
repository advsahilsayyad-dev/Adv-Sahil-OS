import 'dart:convert';

const maxDraftCharacters = 250000;
const maxDraftRichJsonCharacters = 2 * 1024 * 1024;

/// Only formatting that this editor can preserve is admitted. Unknown keys,
/// embeds and edit-operation deltas are never silently converted to plain text.
List<Map<String, dynamic>> decodeDraftDelta(String body, String richJson) {
  if (body.length > maxDraftCharacters) {
    throw const FormatException('This draft is too large for the editor.');
  }
  if (richJson.isEmpty) {
    return [
      {'insert': body.endsWith('\n') ? body : '$body\n'},
    ];
  }
  if (richJson.length > maxDraftRichJsonCharacters) {
    throw const FormatException('This draft has too much formatting data.');
  }
  final value = jsonDecode(richJson);
  if (value is! List || value.isEmpty || value.length > 100000) {
    throw const FormatException('The saved formatting is not a document.');
  }
  final result = <Map<String, dynamic>>[];
  final text = StringBuffer();
  for (final item in value) {
    if (item is! Map ||
        item['insert'] is! String ||
        item.keys.any((k) => k != 'insert' && k != 'attributes')) {
      throw const FormatException(
        'This draft contains an unsupported embedded item or operation.',
      );
    }
    final insert = item['insert'] as String;
    if (insert.isEmpty)
      throw const FormatException('The draft has an empty text operation.');
    text.write(insert);
    if (text.length > maxDraftCharacters + 1) {
      throw const FormatException('This draft is too large for the editor.');
    }
    final attributes = item['attributes'];
    if (attributes != null && attributes is! Map) {
      throw const FormatException('The saved formatting is invalid.');
    }
    final formatted = <String, dynamic>{};
    if (attributes is Map) {
      for (final entry in attributes.entries) {
        final key = entry.key;
        final attr = entry.value;
        var valid = false;
        if (['bold', 'italic', 'underline', 'strike'].contains(key))
          valid = attr is bool;
        if (key == 'header') valid = attr is int && attr >= 1 && attr <= 6;
        if (key == 'align')
          valid = ['left', 'center', 'right', 'justify'].contains(attr);
        if (key == 'list') valid = ['bullet', 'ordered'].contains(attr);
        if (key == 'color')
          valid = attr is String && RegExp(r'^#[a-fA-F0-9]{6}$').hasMatch(attr);
        // Quill automatically marks URLs when typing. Keep the attribute, but
        // the editor's launch handler only opens explicit HTTPS addresses.
        if (key == 'link')
          valid =
              attr is String &&
              attr.length <= 2048 &&
              !RegExp(r'[\x00-\x1f]').hasMatch(attr);
        if (!valid || key is! String) {
          throw const FormatException(
            'This draft uses formatting that this editor cannot safely preserve.',
          );
        }
        formatted[key] = attr;
      }
    }
    result.add({
      'insert': insert,
      if (formatted.isNotEmpty) 'attributes': formatted,
    });
  }
  final plain = text.toString();
  if (!plain.endsWith('\n')) {
    throw const FormatException('The saved formatted document is incomplete.');
  }
  // Quill's terminal newline is structural. Ignore at most that one newline
  // when comparing with a legacy plain-text copy; other text must agree.
  if (plain != body && plain.substring(0, plain.length - 1) != body) {
    throw const FormatException(
      'The saved text and formatting disagree. Both versions are preserved.',
    );
  }
  return result;
}

String plainTextFromDraftDelta(List<Map<String, dynamic>> delta) =>
    delta.map((op) => op['insert'] as String).join();

class DraftTemplate {
  const DraftTemplate(this.title, this.body);
  final String title;
  final String body;
}

/// These are organisational headings, not generated legal allegations,
/// findings, statutory advice or filing-ready documents.
const draftTemplates = <DraftTemplate>[
  DraftTemplate('Blank draft', ''),
  DraftTemplate(
    'Case note',
    'Case reference:\n\nInstructions received:\n\nFacts and dates:\n\nDocuments reviewed:\n\nPoints for consideration:\n\nNext steps:\n',
  ),
  DraftTemplate(
    'Written submission outline',
    'Court / authority:\n\nCase number:\n\nParties:\n\nBackground:\n\nIssues:\n\nSubmissions:\n\nAuthorities relied upon:\n\nRelief requested:\n\nDate and place:\n',
  ),
  DraftTemplate(
    'Letter outline',
    'Date:\n\nTo:\n\nSubject:\n\nReference:\n\nBody:\n\nEnclosures:\n\nSignature:\n',
  ),
  DraftTemplate(
    'मराठी टिपण',
    'प्रकरणाचा संदर्भ:\n\nमिळालेल्या सूचना:\n\nघटना व तारखा:\n\nकागदपत्रे:\n\nविचाराचे मुद्दे:\n\nपुढील काम:\n',
  ),
  DraftTemplate(
    'हिंदी टिप्पणी',
    'प्रकरण का संदर्भ:\n\nप्राप्त निर्देश:\n\nघटनाएँ और तारीखें:\n\nदस्तावेज़:\n\nविचार के मुद्दे:\n\nअगला कार्य:\n',
  ),
  DraftTemplate(
    "Civil application outline",
    "Court / authority:\n\nCase number and parties:\n\nApplication and purpose:\n\nRelevant facts and dates:\n\nGrounds and applicable provisions (verify):\n\nRelief requested:\n\nVerification and signature:\n",
  ),
  DraftTemplate(
    "Legal notice outline",
    "Date and mode of service:\n\nSender / client:\n\nRecipient:\n\nSubject:\n\nFacts and chronology:\n\nRelevant documents:\n\nDemand / requested action:\n\nApplicable time period (verify):\n\nReservation of rights:\n\nSignature:\n",
  ),
  DraftTemplate(
    "Cheque dishonour notice outline",
    "Client and recipient:\n\nUnderlying transaction and liability:\n\nCheque details:\n\nPresentation and bank return details:\n\nDate of receipt of return information:\n\nApplicable notice requirements and dates (verify):\n\nDemand and service details:\n\nSignature:\n",
  ),
  DraftTemplate(
    "Affidavit outline",
    "Court / authority:\n\nDeponent identification:\n\nPersonal knowledge and sources:\n\nNumbered facts:\n\nVerification:\n\nPlace, date and signature:\n",
  ),
  DraftTemplate(
    "Legal opinion outline",
    "Client instructions:\n\nQuestion presented:\n\nFacts and assumptions:\n\nDocuments examined:\n\nApplicable law and authorities (verify):\n\nAnalysis and options:\n\nRisks, limitations and next steps:\n",
  ),
  DraftTemplate(
    "Client conference record",
    "Date and attendees:\n\nClient instructions:\n\nFacts communicated:\n\nDocuments received:\n\nQuestions outstanding:\n\nAgreed next steps and deadlines:\n",
  ),
  DraftTemplate(
    "मराठी लेखी युक्तिवाद",
    "न्यायालय / प्राधिकरण:\n\nप्रकरण क्रमांक व पक्षकार:\n\nप्रकरणाची पार्श्वभूमी:\n\nनिर्णयासाठी मुद्दे:\n\nमुद्देनिहाय युक्तिवाद:\n\nलागू कायदा व निर्णय (पडताळून):\n\nमागणी:\n\nदिनांक व स्वाक्षरी:\n",
  ),
  DraftTemplate(
    "मराठी कायदेशीर नोटीस",
    "दिनांक:\n\nप्रति:\n\nअशिलाचे नाव व पत्ता:\n\nविषय:\n\nघटनाक्रम:\n\nसंबंधित कागदपत्रे:\n\nमागणी व पालनाची मुदत (पडताळून):\n\nनोटीस देण्याची पद्धत:\n\nस्वाक्षरी:\n",
  ),
  DraftTemplate(
    "मराठी धनादेश अनादर नोटीस",
    "अशिलाचे व समोरील व्यक्तीचे तपशील:\n\nमूळ व्यवहार व देय रक्कम:\n\nधनादेशाचा तपशील:\n\nबँकेचा परतावा व कारण:\n\nपरताव्याची माहिती मिळाल्याचा दिनांक:\n\nलागू कायदेशीर अटी व मुदती (पडताळून):\n\nमागणी व नोटीस पाठवण्याचा तपशील:\n\nस्वाक्षरी:\n",
  ),
  DraftTemplate(
    "मराठी पोलीस तक्रार अर्ज",
    "प्रति, पोलीस अधिकारी:\n\nअर्जदाराचा तपशील:\n\nविषय:\n\nघटना व तारखांचा क्रम:\n\nसंबंधित व्यक्ती व कागदपत्रे:\n\nझालेले नुकसान / परिणाम:\n\nविनंती:\n\nदिनांक व स्वाक्षरी:\n",
  ),
  DraftTemplate(
    "मराठी अर्ज व प्रार्थना",
    "न्यायालय:\n\nप्रकरण क्रमांक:\n\nपक्षकार:\n\nअर्जाचा उद्देश:\n\nघटना व कारणे:\n\nलागू तरतूद (पडताळून):\n\nप्रार्थना:\n\nदिनांक व स्वाक्षरी:\n",
  ),
  DraftTemplate(
    "हिंदी कानूनी नोटिस",
    "दिनांक:\n\nप्रति:\n\nमुवक्किल का विवरण:\n\nविषय:\n\nतथ्य और घटनाक्रम:\n\nसंबंधित दस्तावेज:\n\nमांग और लागू समय सीमा (सत्यापित करें):\n\nनोटिस भेजने का विवरण:\n\nहस्ताक्षर:\n",
  ),
  DraftTemplate(
    "हिंदी लिखित तर्क",
    "न्यायालय / प्राधिकरण:\n\nप्रकरण संख्या और पक्षकार:\n\nपृष्ठभूमि:\n\nविचारणीय मुद्दे:\n\nतर्क:\n\nलागू कानून और निर्णय (सत्यापित करें):\n\nप्रार्थना:\n\nदिनांक और हस्ताक्षर:\n",
  ),
  DraftTemplate(
    "हिंदी प्रार्थना पत्र",
    "न्यायालय:\n\nप्रकरण संख्या:\n\nपक्षकार:\n\nआवेदन का उद्देश्य:\n\nतथ्य और कारण:\n\nलागू प्रावधान (सत्यापित करें):\n\nप्रार्थना:\n\nदिनांक और हस्ताक्षर:\n",
  ),
];

List<DraftTemplate> filterDraftTemplates(String query) {
  final terms = query.trim().toLowerCase().split(RegExp(r'\s+'))
      .where((term) => term.isNotEmpty).toList();
  return draftTemplates.where((template) {
    final text = '${template.title} ${template.body}'.toLowerCase();
    return terms.every((term) => text.contains(term));
  }).toList(growable: false);
}
