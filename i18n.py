"""Arabic interface texts.

English text is the key. `Translator.tr(text)` returns the Arabic text (logical order, not yet shaped) or the
original when there is no translation. Messages that contain numbers or names are matched with PATTERNS.
"""
import re

STATIC = {
    # ---- main window
    "Open DOCX": "فتح ملف DOCX",
    "Run proofreading": "بدء التدقيق",
    "Apply all & export…": "تطبيق الكل وتصدير…",
    "No document selected": "لم يتم اختيار مستند",
    "Type:": "النوع:",
    "Status:": "الحالة:",
    "All": "الكل",
    "Accept all pending": "قبول كل المعلّق",
    "Reject all pending": "رفض كل المعلّق",
    "Reset shown to pending": "إعادة المعروض إلى معلّق",
    "Suggestions — select one to review (Ctrl/Shift to select several)":
        "الاقتراحات — اختر اقتراحًا لمراجعته (Ctrl/Shift لتحديد عدة اقتراحات)",
    "Status": "الحالة", "Type": "النوع", "Where": "الموضع", "Original text": "النص الأصلي",
    "Suggestion": "الاقتراح", "Review": "المراجعة",
    "Suggested replacement (editable before you accept)": "البديل المقترح (يمكن تعديله قبل القبول)",
    "Accept": "قبول", "Reject": "رفض", "Pending": "معلّق", "Accepted": "مقبول", "Rejected": "مرفوض",
    "Never change": "عدم التغيير", "Add word…": "إضافة كلمة…",
    "Export reviewed DOCX…": "تصدير المستند بعد المراجعة…",
    "Ready. The original document is never modified.": "جاهز. لا يتم تعديل المستند الأصلي أبدًا.",
    "Context:": "السياق:", "Original:": "الأصل:", "Suggested:": "المقترح:",
    # ---- menus
    "File": "ملف", "Open DOCX…": "فتح ملف DOCX…", "Export as Word tracked changes": "تصدير كتعديلات متتبَّعة في Word",
    "Exit": "خروج", "Edit": "تحرير", "Undo": "تراجع", "Redo": "إعادة",
    "Save session now": "حفظ الجلسة الآن", "Forget saved session for this file": "حذف الجلسة المحفوظة لهذا الملف",
    "View": "عرض", "Document view (like Word)…": "عرض المستند (مثل Word)…",
    "Rules": "القواعد", "Add words to the dictionary…": "إضافة كلمات إلى القاموس…",
    "Custom replacement rules…": "قواعد الاستبدال المخصّصة…", "Reload dictionaries": "إعادة تحميل القواميس",
    "Open dictionaries folder": "فتح مجلد القواميس",
    "Punctuation spacing rules": "قواعد المسافات حول علامات الترقيم",
    "Collapse double spaces": "دمج المسافات المزدوجة",
    "Repeated-word rule": "قاعدة الكلمة المكررة",
    "Attach a standalone waw (و) to the next word": "وصل الواو المنفصلة بالكلمة التالية",
    "Grammar: tam / yatim + feminine noun": "نحو: تم / يتم + اسم مؤنث",
    "Dictionary spell-check (guesses the correct spelling)": "التدقيق بالقاموس (يقترح الإملاء الصحيح)",
    "Tanween style: write the fathatan before the alef": "نمط التنوين: كتابة الفتحتين قبل الألف",
    "Fix Arabic display (joins letters, right-to-left)": "إصلاح عرض العربية (وصل الحروف، من اليمين إلى اليسار)",
    "Accuracy statistics…": "إحصاءات الدقة…", "Help": "مساعدة", "System check…": "فحص النظام…",
    "Keyboard shortcuts": "اختصارات لوحة المفاتيح",
    "Language / اللغة": "اللغة / Language",
    "Shape menu text (turn on if menu Arabic looks reversed)": "تشكيل نص القوائم (فعّله إن ظهر العربي معكوسًا)",
    # ---- categories / sources / places
    "Hamza/Alef": "همزة/ألف", "Taa marbuta": "تاء مربوطة", "Alef maqsura": "ألف مقصورة", "Tanween": "تنوين",
    "Tanween style": "نمط التنوين", "Spelling": "إملاء", "Repeated word": "كلمة مكررة",
    "Punctuation": "علامات الترقيم", "Spacing": "مسافات", "Grammar": "نحو", "Dictionary": "قاموس",
    "Custom": "مخصّص",
    "dictionary": "قاموس", "custom rule": "قاعدة مخصّصة", "built-in": "مدمج",
    "dictionary check": "فحص القاموس", "style rule": "قاعدة أسلوب",
    "Body": "المتن", "Header": "الرأس", "Footer": "التذييل", "Footnote": "حاشية", "Endnote": "تعليق ختامي",
    "Notes": "الحواشي", "Arabic Proofreader": "المدقق العربي", "English": "English", "العربية": "العربية",
    # ---- message box titles and common messages
    "Select a suggestion": "اختر اقتراحًا", "Choose a suggestion first.": "اختر اقتراحًا أولًا.",
    "Nothing to do": "لا يوجد ما يلزم فعله", "No matching suggestions in the current view.":
        "لا توجد اقتراحات مطابقة في العرض الحالي.",
    "Open a file": "افتح ملفًا", "Choose a .docx document first.": "اختر مستند .docx أولًا.",
    "Choose a Word document": "اختر مستند Word", "Word document": "مستند Word",
    "Could not open document": "تعذّر فتح المستند", "Run again?": "التدقيق مرة أخرى؟",
    "Running again resets your Accept/Reject decisions. Continue?":
        "إعادة التدقيق تمسح قراراتك بالقبول والرفض. هل تريد المتابعة؟",
    "Proofreading failed": "فشل التدقيق", "Proofreading": "التدقيق",
    "Checking the document… (the dictionary loads the first time, a few seconds)":
        "جارٍ فحص المستند… (يتم تحميل القاموس في المرة الأولى، بضع ثوانٍ)",
    "Continue earlier session?": "متابعة الجلسة السابقة؟",
    "The saved session for this file was deleted.": "تم حذف الجلسة المحفوظة لهذا الملف.",
    "Not a single word": "ليست كلمة واحدة", "This option is for single words only.":
        "هذا الخيار للكلمات المفردة فقط.",
    "Apply all": "تطبيق الكل", "No document": "لا يوجد مستند", "Open a document first.": "افتح مستندًا أولًا.",
    "Nothing accepted": "لم يتم قبول أي اقتراح", "Accept at least one suggestion before exporting.":
        "اقبل اقتراحًا واحدًا على الأقل قبل التصدير.",
    "Save reviewed document": "حفظ المستند بعد المراجعة", "Export complete": "اكتمل التصدير",
    "Export failed": "فشل التصدير", "Document view": "عرض المستند",
    "Dictionary updated. Run proofreading to apply it (this resets your decisions).":
        "تم تحديث القاموس. شغّل التدقيق لتطبيقه (سيؤدي ذلك إلى مسح قراراتك).",
    "Setting saved. Run proofreading again to apply it.": "تم حفظ الإعداد. شغّل التدقيق مرة أخرى لتطبيقه.",
    "Dictionaries reloaded. Run proofreading to apply.": "تمت إعادة تحميل القواميس. شغّل التدقيق للتطبيق.",
    "Dictionary warning": "تنبيه القاموس", "Could not open folder": "تعذّر فتح المجلد",
    "Custom rules saved. Choose “Run proofreading” to apply them.":
        "تم حفظ القواعد المخصّصة. اختر «بدء التدقيق» لتطبيقها.",
    "System check copied to the clipboard.": "تم نسخ فحص النظام إلى الحافظة.",
    "Delete all recorded statistics?": "هل تريد حذف كل الإحصاءات المسجّلة؟",
    "Reset statistics": "إعادة ضبط الإحصاءات", "Close": "إغلاق", "Copy to clipboard": "نسخ إلى الحافظة",
    "Accuracy statistics": "إحصاءات الدقة", "System check": "فحص النظام",
    "No decisions recorded yet": "لم تُسجَّل قرارات بعد",
    "Reviewed": "تمت مراجعته", "Edited": "عُدِّل", "Accept rate": "نسبة القبول", "Advice": "نصيحة",
    "Nothing to undo.": "لا يوجد ما يمكن التراجع عنه.", "Nothing to redo.": "لا يوجد ما يمكن إعادته.",
    "an earlier day": "يوم سابق",
    "How often you accepted, rejected or edited each type of suggestion. Only decisions made one by one count (not the bulk buttons). Use this to find rules that are mostly rejected, and types that are safe to accept in bulk.":
        "عدد المرات التي قبلت فيها كل نوع من الاقتراحات أو رفضته أو عدّلته. تُحتسب القرارات الفردية فقط (وليس أزرار الإجراء الجماعي). استخدمها لمعرفة القواعد التي تُرفض غالبًا والأنواع الآمنة للقبول الجماعي.",
    "mostly rejected - consider switching this rule off or narrowing it":
        "تُرفض غالبًا — فكّر في إيقاف هذه القاعدة أو تضييقها",
    "very reliable - safe to use Accept all for this type": "موثوقة جدًا — يمكن استخدام «قبول الكل» لهذا النوع",
    "not enough decisions yet (need 10)": "لا توجد قرارات كافية بعد (يلزم 10)",
    "review as usual": "راجع كالمعتاد",
    "In the suggestions list:\n  Enter / A  = Accept (then jump to next pending)\n  Delete / R = Reject\n  U = Back to pending\n\nCtrl+O open · F5 proofread · Ctrl+E export":
        "في قائمة الاقتراحات:\n  Enter / A = قبول (ثم الانتقال إلى التالي)\n  Delete / R = رفض\n  U = إعادته إلى معلّق\n\nCtrl+O فتح · F5 تدقيق · Ctrl+E تصدير · Ctrl+Z تراجع",
    # ---- rules dialog
    "Custom replacement rules": "قواعد الاستبدال المخصّصة",
    "Create your own rules. Each rule produces suggestions that you still review and accept. Example: rule type 'Word ends with', find ي, replace ى. Use exceptions for words that must not change (separate them with spaces).":
        "أنشئ قواعدك الخاصة. كل قاعدة تنتج اقتراحات تراجعها أنت وتقبلها. مثال: نوع القاعدة «الكلمة تنتهي بـ»، ابحث عن ي، واستبدلها بـ ى. استخدم الاستثناءات للكلمات التي يجب ألا تتغير (افصل بينها بمسافات).",
    "Whole word": "كلمة كاملة", "Word ends with": "الكلمة تنتهي بـ", "Word starts with": "الكلمة تبدأ بـ",
    "Contains (inside a word)": "تحتوي على (داخل الكلمة)", "Regular expression (advanced)": "تعبير نمطي (متقدم)",
    "Replace one word (any prefix)": "استبدال كلمة واحدة (مع أي سابقة)",
    "Rule details": "تفاصيل القاعدة", "Quick start": "بداية سريعة", "Rule type": "نوع القاعدة", "Find": "ابحث عن",
    "Replace with": "استبدل بـ", "Replace": "استبدال", "Exceptions": "الاستثناءات",
    "Minimum word length": "أقل طول للكلمة", "Category label": "اسم الفئة", "Note": "ملاحظة",
    "Whole word: also match with prefixes (waw, fa, ba, lam, al)": "كلمة كاملة: مطابقة مع السوابق أيضًا (و، ف، ب، ل، ال)",
    "Rule is enabled": "القاعدة مفعّلة", "Add as new rule": "إضافة كقاعدة جديدة",
    "Update selected": "تحديث المحدد", "Delete selected": "حذف المحدد", "Enable / disable": "تفعيل / تعطيل",
    "Test the rule on a sample": "جرّب القاعدة على عيّنة", "Test": "تجربة",
    "Save and close": "حفظ وإغلاق", "Cancel": "إلغاء", "Invalid rule": "قاعدة غير صالحة",
    "Select a rule": "اختر قاعدة", "Select a rule in the list first.": "اختر قاعدة من القائمة أولًا.",
    "On": "مفعّلة",
    # ---- words dialog
    "Add words to the dictionary": "إضافة كلمات إلى القاموس",
    "Teach the app your own vocabulary. Changes are saved at once. After closing this window the document is checked again if you have not made any decisions yet.":
        "علّم البرنامج مفرداتك الخاصة. تُحفظ التغييرات فورًا. بعد إغلاق هذه النافذة يُعاد فحص المستند إن لم تكن قد اتخذت أي قرار بعد.",
    "My words": "كلماتي", "Corrections (wrong → right)": "التصحيحات (خطأ ← صواب)", "Protected terms": "المصطلحات المحمية",
    "Words listed here are treated as correct by the dictionary check, also with attached prefixes (و ف ب ل ال) and common endings. Use them for names, technical terms and new words. Type several words separated by spaces, commas or new lines.":
        "الكلمات المدرجة هنا تُعدّ صحيحة في فحص القاموس، مع السوابق الملتصقة (و ف ب ل ال) واللواحق الشائعة. استخدمها للأسماء والمصطلحات التقنية والكلمات الجديدة. اكتب عدة كلمات مفصولة بمسافات أو فواصل أو أسطر جديدة.",
    "Teach the app a mistake: whenever it finds the wrong form it suggests the right form. Single words also work with attached prefixes (a pair for كمبيوتر also fixes للكمبيوتر). A wrong form with spaces is replaced as a phrase.":
        "علّم البرنامج خطأً: كلما وجد الصورة الخاطئة اقترح الصورة الصحيحة. تعمل الكلمات المفردة مع السوابق الملتصقة أيضًا (زوج كمبيوتر يصحّح للكمبيوتر أيضًا). الصورة الخاطئة التي تحتوي مسافات تُستبدل كعبارة.",
    "Words and phrases listed here are never changed by any rule (names, product names, fixed expressions). Unlike 'My words' they are matched exactly as written.":
        "الكلمات والعبارات المدرجة هنا لا تغيّرها أي قاعدة (الأسماء وأسماء المنتجات والتعابير الثابتة). وعلى عكس «كلماتي» تُطابَق كما كُتبت تمامًا.",
    "Add": "إضافة", "Import from .txt file…": "استيراد من ملف .txt…", "Your words": "كلماتك",
    "Wrong": "الخطأ", "Right": "الصواب", "Add pair": "إضافة زوج", "Import from file…": "استيراد من ملف…",
    "File format for import: one pair per line, written wrong=right (or wrong,right).":
        "تنسيق ملف الاستيراد: زوج واحد في كل سطر بصيغة الخطأ=الصواب (أو الخطأ،الصواب).",
    "Nothing to add": "لا يوجد ما يُضاف", "Type a word first.": "اكتب كلمة أولًا.",
    "Cannot add": "تعذّرت الإضافة", "Import finished": "انتهى الاستيراد",
    "Could not read the file": "تعذّرت قراءة الملف", "Choose a text file": "اختر ملفًا نصيًا",
    "Choose a file with one word per line": "اختر ملفًا فيه كلمة واحدة في كل سطر",
    "Choose a file with wrong=right pairs": "اختر ملفًا فيه أزواج الخطأ=الصواب",
    "Both the wrong and the right form are needed.": "يلزم إدخال الصورة الخاطئة والصحيحة معًا.",
    "The wrong and the right form are the same.": "الصورتان الخاطئة والصحيحة متطابقتان.",
    # ---- document view
    "Show:": "عرض:", "Original": "الأصل", "After accepted changes": "بعد التغييرات المقبولة",
    "Highlight suggestions": "تمييز الاقتراحات", "Zoom:": "التكبير:",
    # ---- explanations
    "Feminine nouns/adjectives end with ة, not ه. If this ه is the pronoun «his», reject.":
        "الأسماء والصفات المؤنثة تنتهي بتاء مربوطة (ة) لا بهاء (ه). إذا كانت هذه الهاء ضمير الغائب فارفض الاقتراح.",
    "Remove the accidental repeated word.": "احذف الكلمة المكررة بالخطأ.",
    "The conjunction «و» is attached to the following word.": "تُوصل واو العطف بالكلمة التي بعدها.",
    "Collapse repeated spaces into one.": "دمج المسافات المتكررة في مسافة واحدة.",
    "Remove whitespace immediately before punctuation.": "احذف المسافة قبل علامة الترقيم مباشرة.",
    "Add a space after punctuation.": "أضف مسافة بعد علامة الترقيم.",
}

_Q = r"«([^»]*)»"


def _ar(template):
    return lambda m: template.format(*m.groups())


PATTERNS = [
    (re.compile(r"^Hamza/alef spelling: the standard form is " + _Q + r"\.$"), _ar("إملاء الهمزة/الألف: الصورة الصحيحة «{0}».")),
    (re.compile(r"^Final ي/ى spelling: the standard form is " + _Q + r"\.$"), _ar("رسم الياء/الألف المقصورة في آخر الكلمة: الصورة الصحيحة «{0}».")),
    (re.compile(r"^Tanween al-fath is written on the alef: " + _Q + r"\.$"), _ar("تنوين الفتح يُكتب على الألف: «{0}».")),
    (re.compile(r"^Standard spelling: " + _Q + r"\.$"), _ar("الإملاء الصحيح: «{0}».")),
    (re.compile(r"^The verb should agree with the feminine noun " + _Q + ": " + _Q + r"\. Verify the sentence before accepting\.$"),
     _ar("يجب أن يطابق الفعل الاسم المؤنث «{0}»: «{1}». تحقق من الجملة قبل القبول.")),
    (re.compile(_Q + " is feminine, so the demonstrative should be " + _Q + r"\. Verify the sentence before accepting\.$"),
     _ar("«{0}» مؤنثة، لذا يجب أن يكون اسم الإشارة «{1}». تحقق من الجملة قبل القبول.")),
    (re.compile(r"^Style: the fathatan is written on the letter before the alef \(" + _Q + r"\)\. Switch this off in Rules if you prefer the alef first\.$"),
     _ar("أسلوب: تُكتب الفتحتان على الحرف الذي قبل الألف («{0}»). أوقف هذه القاعدة من قائمة «القواعد» إن كنت تفضّل الألف أولًا.")),
    (re.compile(r"^" + _Q + r" is not in the Arabic dictionary\. Closest valid spelling: " + _Q + r"\. This is a guess – check the sentence\.(.*)$", re.S),
     lambda m: f"«{m[1]}» غير موجودة في القاموس العربي. أقرب إملاء صحيح: «{m[2]}». هذا تخمين فقط — تحقق من الجملة."
     + (" احتمالات أخرى: " + re.sub(r"^ Other possibilities: (.*) \(edit the suggestion if needed\)\.$", r"\1", m[3])
        + " (عدّل الاقتراح عند الحاجة)." if "Other possibilities" in m[3] else "")),
    (re.compile(r"^Custom rule: " + _Q + " → " + _Q + r"\.(.*)$", re.S), lambda m: f"قاعدة مخصّصة: «{m[1]}» ← «{m[2]}»." + m[3]),
    (re.compile(r"^Arabic Proofreader (\d[\d.]*)$"), _ar("المدقق العربي {0}")),
    (re.compile(r"^A find-and-replace turned «الى» into «إلى» inside a word\. Standard form: " + _Q + r"\.$"),
     _ar("استبدال تلقائي حوّل «الى» إلى «إلى» داخل كلمة. الصورة الصحيحة: «{0}».")),
    # ---- status bar and messages
    (re.compile(r"^Found (\d+) suggestion\(s\)\. Nothing has been changed\.$"), _ar("تم العثور على {0} اقتراحًا. لم يتم تغيير أي شيء.")),
    (re.compile(r"^Restored (\d+) decision\(s\) from your earlier session\.$"), _ar("تمت استعادة {0} قرارًا من جلستك السابقة.")),
    (re.compile(r"^Warning: (.*)$", re.S), _ar("تحذير: {0}")),
    (re.compile(r"^Loaded (\d+) paragraphs\. Original file is read-only\.$"), _ar("تم تحميل {0} فقرة. الملف الأصلي للقراءة فقط.")),
    (re.compile(r"^Pending (\d+) · Accepted (\d+) · Rejected (\d+) · Total (\d+)$"),
     _ar("معلّق {0} · مقبول {1} · مرفوض {2} · الإجمالي {3}")),
    (re.compile(r"^(Accepted|Rejected|Pending): (\d+) suggestion\(s\)\.$"), lambda m: f"{STATIC[m[1]]}: {m[2]} اقتراحًا."),
    (re.compile(r"^(Undid|Redid) (\d+) change\(s\)\.$"), lambda m: ("تم التراجع عن " if m[1] == "Undid" else "تمت إعادة ") + f"{m[2]} تغييرًا."),
    (re.compile(r"^Session saved \((\d+) decision\(s\)\)\.$"), _ar("تم حفظ الجلسة ({0} قرارًا).")),
    (re.compile(r"^You already reviewed this file on (.*) \((\d+) decision\(s\) saved\)\.$"),
     _ar("سبق أن راجعت هذا الملف في {0} (تم حفظ {1} قرارًا).")),
    (re.compile(r"^Restore those decisions\?$"), lambda m: "هل تريد استعادة هذه القرارات؟"),
    (re.compile(r"^«(.*)» was added to custom_terms\.json and will not be suggested again\.$"),
     _ar("أُضيفت «{0}» إلى custom_terms.json ولن تُقترح مرة أخرى.")),
    (re.compile(r"^Accept all (\d+) pending suggestion\(s\) and export\?$"), _ar("هل تريد قبول كل الاقتراحات المعلّقة ({0}) ثم التصدير؟")),
    (re.compile(r"^\((\d+) already accepted, (\d+) rejected stay as they are\.\)$"), _ar("({0} مقبولة سابقًا، و{1} مرفوضة تبقى كما هي.)")),
    (re.compile(r"^(\d+) dictionary guess\(es\) will NOT be applied \(they are guesses\)\. Review them with Type = Dictionary if you want them\.$"),
     _ar("لن يتم تطبيق {0} من تخمينات القاموس (لأنها تخمينات). راجعها بتحديد النوع = قاموس إن أردتها.")),
    (re.compile(r"^(\d+) dictionary guess\(es\) stay pending\. Set Type = Dictionary to review and accept them\.$"),
     _ar("{0} من تخمينات القاموس تبقى معلّقة. حدّد النوع = قاموس لمراجعتها وقبولها.")),
    (re.compile(r"^(Accept|Reject|Reset) all$"), lambda m: {"Accept": "قبول الكل", "Reject": "رفض الكل", "Reset": "إعادة الكل"}[m[1]]),
    (re.compile(r"^(Accept|Reject|Reset) (\d+) suggestion\(s\) in the current view\?$"),
     lambda m: {"Accept": "قبول", "Reject": "رفض", "Reset": "إعادة"}[m[1]] + f" {m[2]} اقتراحًا في العرض الحالي؟"),
    (re.compile(r"^A new DOCX copy was created with (\d+) change\(s\)\. The original was not changed\.$"),
     _ar("تم إنشاء نسخة DOCX جديدة فيها {0} تغييرًا. لم يتم تغيير الأصل.")),
    (re.compile(r"^The changes are Word tracked changes: accept or reject them in Word's Review tab\.$"),
     lambda m: "التغييرات معلَّمة كتعديلات متتبَّعة في Word: اقبلها أو ارفضها من تبويب «مراجعة»."),
    (re.compile(r"^A list of the changes was saved as:$"), lambda m: "تم حفظ قائمة بالتغييرات باسم:"),
    (re.compile(r"^Created reviewed copy: (.*)  \((\d+) change\(s\) applied\)$"), _ar("تم إنشاء النسخة المراجَعة: {0}  (تم تطبيق {1} تغييرًا)")),
    (re.compile(r"^Skipped:$"), lambda m: "تم تخطي:"),
    (re.compile(r"^Dictionary updated and the document was checked again\. (.*)$", re.S), _ar("تم تحديث القاموس وإعادة فحص المستند. {0}")),
    (re.compile(r"^Exports will be (Word tracked changes|plain edited text)\.$"),
     lambda m: "ستكون الملفات المصدَّرة " + ("بتعديلات Word المتتبَّعة." if "tracked" in m[1] else "بنص معدَّل عادي.")),
    (re.compile(r"^Proofreading… \(the dictionary loads the first time, a few seconds\)$"), lambda m: "جارٍ التدقيق… (يتم تحميل القاموس في المرة الأولى، بضع ثوانٍ)"),
    (re.compile(r"^Drawing… (\d+)%$"), _ar("جارٍ الرسم… {0}%")),
    (re.compile(r"^(\d+) change\(s\):$"), _ar("{0} تغييرًا:")),
    (re.compile(r"^(\d+) word\(s\)(.*)$"), lambda m: f"{m[1]} كلمة" + (" (عرض الأحدث فقط)" if m[2] else "")),
    (re.compile(r"^(\d+) new word\(s\) added\.$"), _ar("تمت إضافة {0} كلمة جديدة.")),
    (re.compile(r"^(\d+) pair\(s\) added, (\d+) line\(s\) skipped\.$"), _ar("تمت إضافة {0} زوجًا، وتم تخطي {1} سطرًا.")),
]


class Translator:
    def __init__(self, arabic=False):
        self.arabic = arabic

    def tr(self, text):
        """Arabic text in logical order, or the original text."""
        if not self.arabic or not text:
            return text
        hit = STATIC.get(text)
        if hit is not None:
            return hit
        for rx, fn in PATTERNS:
            m = rx.match(text)
            if m:
                return fn(m)
        if "\n" in text:
            return "\n".join(self.tr(line) for line in text.split("\n"))
        if "  " in text:
            return "  ".join(self.tr(part) for part in text.split("  "))
        stripped = text.strip()
        if stripped != text and stripped:
            return text.replace(stripped, self.tr(stripped), 1)
        return text
