import 'dart:ui';

import 'package:flutter/material.dart';

const appVersion = '1.0 RC2 - Preview 1';
final language = ValueNotifier<String>('en');
final glassEffects = ValueNotifier<bool>(true);

String tr(String key) => _translations[language.value]?[key] ?? key;

const _translations = <String, Map<String, String>>{
  'hi': {
    'Home': 'होम',
    'Practice center': 'कार्यालय केंद्र',
    'Deadlines': 'समय सीमाएँ',
    'Search workspace': 'कार्यालय में खोजें',
    'Search': 'खोजें',
    'Cases': 'मुकदमे',
    'Diary': 'डायरी',
    'New case': 'नया मुकदमा',
    'My cases': 'मेरे मुकदमे',
    'Active cases': 'चालू मुकदमे',
    'Today': 'आज',
    'Date awaited': 'तारीख प्रतीक्षित',
    'Today’s court board': 'आज का कोर्ट बोर्ड',
    'Your digital chamber': 'आपका डिजिटल कार्यालय',
    'Client directory': 'मुवक्किल',
    'Drafting studio': 'ड्राफ्टिंग',
    'Office tasks and accounts': 'कार्य और हिसाब',
    'Documents': 'दस्तावेज़',
    'Court browser': 'कोर्ट ब्राउज़र',
    'Encrypted backup': 'सुरक्षित बैकअप',
    'Import cases': 'मुकदमे आयात करें',
    'Hearing alerts': 'पेशी के अलर्ट',
    'Workspace settings': 'सेटिंग्स',
    'Chamber branding': 'कार्यालय का नाम',
    'Appearance': 'दिखावट',
    'Language': 'भाषा',
    'Sign out': 'साइन आउट',
    'Search cases': 'मुकदमे खोजें',
    'Combined court diary': 'संयुक्त कोर्ट डायरी',
    'Court / authority': 'कोर्ट / प्राधिकरण',
    'Pending': 'लंबित',
    'Disposed': 'निस्तारित',
    'Archived': 'संग्रहित',
    'All': 'सभी',
    'Day': 'दिन',
    '7 days': '7 दिन',
    '30 days': '30 दिन',
    'Lock workspace': 'कार्यालय लॉक करें',
    'Offline PIN': 'ऑफ़लाइन पिन',
    'Sync now': 'अभी सिंक करें',
    'Review conflicts': 'अलग बदलाव देखें',
    'Privacy and security': 'गोपनीयता और सुरक्षा',
    'Done': 'पूर्ण',
    'Light': 'हल्का',
    'Dark': 'गहरा',
    'System': 'सिस्टम',
    'Sign in': 'साइन इन',
    'Email': 'ईमेल',
    'Password': 'पासवर्ड',
    'Private legal workspace': 'निजी कानूनी कार्यालय',
  },
  'mr': {
    'Home': 'मुख्यपृष्ठ',
    'Practice center': 'कार्यालय केंद्र',
    'Deadlines': 'मुदती',
    'Search workspace': 'कार्यालयात शोधा',
    'Search': 'शोधा',
    'Cases': 'प्रकरणे',
    'Diary': 'डायरी',
    'New case': 'नवीन प्रकरण',
    'My cases': 'माझी प्रकरणे',
    'Active cases': 'चालू प्रकरणे',
    'Today': 'आज',
    'Date awaited': 'तारीख प्रतीक्षेत',
    'Today’s court board': 'आजचा कोर्ट बोर्ड',
    'Your digital chamber': 'आपले डिजिटल कार्यालय',
    'Client directory': 'पक्षकार',
    'Drafting studio': 'मसुदा लेखन',
    'Office tasks and accounts': 'कामे आणि हिशेब',
    'Documents': 'कागदपत्रे',
    'Court browser': 'कोर्ट ब्राउझर',
    'Encrypted backup': 'सुरक्षित बॅकअप',
    'Import cases': 'प्रकरणे आयात करा',
    'Hearing alerts': 'सुनावणी सूचना',
    'Workspace settings': 'सेटिंग्ज',
    'Chamber branding': 'कार्यालयाचे नाव',
    'Appearance': 'दिसणे',
    'Language': 'भाषा',
    'Sign out': 'साइन आउट',
    'Search cases': 'प्रकरणे शोधा',
    'Combined court diary': 'एकत्रित कोर्ट डायरी',
    'Court / authority': 'न्यायालय / प्राधिकरण',
    'Pending': 'प्रलंबित',
    'Disposed': 'निकाली',
    'Archived': 'संग्रहित',
    'All': 'सर्व',
    'Day': 'दिवस',
    '7 days': '7 दिवस',
    '30 days': '30 दिवस',
    'Lock workspace': 'कार्यालय लॉक करा',
    'Offline PIN': 'ऑफलाइन पिन',
    'Sync now': 'आता सिंक करा',
    'Review conflicts': 'भिन्न बदल पाहा',
    'Privacy and security': 'गोपनीयता आणि सुरक्षा',
    'Done': 'पूर्ण',
    'Light': 'प्रकाश',
    'Dark': 'गडद',
    'System': 'सिस्टम',
    'Sign in': 'साइन इन',
    'Email': 'ईमेल',
    'Password': 'पासवर्ड',
    'Private legal workspace': 'खाजगी कायदेविषयक कार्यालय',
  },
};

class WorkspaceBackground extends StatelessWidget {
  final Widget child;
  const WorkspaceBackground({super.key, required this.child});
  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    return DecoratedBox(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: dark
              ? const [Color(0xff0b1424), Color(0xff152f44), Color(0xff162235)]
              : const [Color(0xffedf3fb), Color(0xffd8e9f3), Color(0xfff1edf8)],
        ),
      ),
      child: child,
    );
  }
}

/// Blur is bounded to a small clipped surface. It can be disabled on low-memory
/// machines; long case lists use opaque cards instead of one filter per row.
class GlassPanel extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry padding;
  const GlassPanel({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(20),
  });

  @override
  Widget build(BuildContext context) => ValueListenableBuilder<bool>(
    valueListenable: glassEffects,
    builder: (context, enabled, _) {
      final dark = Theme.of(context).brightness == Brightness.dark;
      final surface = Container(
        padding: padding,
        decoration: BoxDecoration(
          color: enabled ? null : (dark ? const Color(0xff203549) : const Color(0xfff8fbff)),
          gradient: enabled ? LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: dark
                ? const [Color(0xe02b455d), Color(0xb0182c40)]
                : const [Color(0xf2ffffff), Color(0xb8eef7ff)],
          ) : null,
          border: Border.all(
            color: dark ? const Color(0x557b9cac) : const Color(0xeeffffff),
          ),
          borderRadius: BorderRadius.circular(24),
        ),
        child: child,
      );
      return ClipRRect(
        borderRadius: BorderRadius.circular(24),
        child: enabled
            ? BackdropFilter(
                filter: ImageFilter.blur(sigmaX: 7, sigmaY: 7),
                child: surface,
              )
            : surface,
      );
    },
  );
}
