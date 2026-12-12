<p align="center"><img src="docs/icon.png" alt="أيقونة قاعة الأفراح" width="96" height="96"></p>

# نظام إدارة قاعات الأفراح — نسخة سطح المكتب Tkinter


الموقع: https://el3ssal.github.io/IS201-Course-Project/index-ar.html ([English](https://el3ssal.github.io/IS201-Course-Project/))
[English](README.md) | العربية

[![CI](https://github.com/el3ssal/IS201-Course-Project/actions/workflows/ci.yml/badge.svg)](https://github.com/el3ssal/IS201-Course-Project/actions/workflows/ci.yml) [![License: MIT OR Apache-2.0](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue.svg)](#الترخيص) [![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](#التثبيت)

تطبيق سطح مكتب لإدارة قاعة أفراح، مشروع مادة مقدمة نظم المعلومات
(IS201) بكلية الحاسبات والذكاء الاصطناعي، جامعة بنها.

يدير العملاء والقاعات وباقات المناسبات والخدمات والحجوزات (مع منع
الحجز المزدوج وتسعير مفصّل) والمدفوعات (مع تأكيد تلقائي عند دفع
30% عربون) وتقارير بسيطة بتصدير CSV — في نافذة سطح مكتب واحدة
وقاعدة بيانات SQLite.

سبع شاشات، ثمانية جداول، بدون أي مكتبات خارجية.

## التقنيات

| المكوّن | التقنية |
|---|---|
| لغة البرمجة | Python 3.12+ (موثّق ومختبَر على 3.12.3) |
| الواجهة | Tkinter / ttk (المكتبة القياسية) |
| قاعدة البيانات | SQLite عبر `sqlite3` |
| تصدير البيانات | `csv` (المكتبة القياسية) |
| الاختبارات | `test_console.py` (13 اختبار) |
| مكتبات خارجية | لا يوجد |

النواة (طبقتا الخدمات وقاعدة البيانات والاختبارات الـ12) متحققة
أيضًا على Python 3.14.3، وشاشات الواجهة لسه محتاجة تأكيد بصري على
الإصدارات الأحدث. على Linux تحتاج حزمة Tkinter من النظام
(`sudo apt install python3-tk`)، وعلى Windows وmacOS تأتي مع
مثبّت Python القياسي.

## المميزات

- **لوحة التحكم** — قاعات نشطة وحجوزات قادمة ومعلّقة ومدفوعات
  الشهر، وزر "Load Demo Data" يضيف بيانات تجريبية في قاعدة فارغة
  فقط وبعد تأكيد.
- **العملاء** — إضافة وتعديل وحذف وبحث بالاسم أو التليفون، ومنع
  تكرار التليفون. الرقم 11 رقمًا بالضبط يبدأ بـ 01.
- **القاعات** — ثلاث حالات (نشطة / صيانة / غير نشطة)، والحجز
  للقاعات النشطة فقط.
- **الباقات والخدمات** — علاقة Many-to-Many بين الباقة وخدماتها.
- **الحجوزات** — إنشاء وعرض وتعديل وإلغاء وحذف، مع معاينة سعر
  مفصّلة وفحص توافر يرفض التداخل ويقبل الحجوزات المتجاورة.
  حذف حجز مدفوع يحتاج تأكيدًا صريحًا يذكر المبلغ المدفوع ويحذّر
  أن سجل مدفوعاته سيُحذف معه.
- **المدفوعات** — نقدي / تحويل بنكي / بطاقة، وسجل append-only،
  وتأكيد تلقائي عند 30% من الإجمالي.
- **البحث والتقارير** — تقارير حجوزات ومدفوعات وملخص قاعات مع
  تصدير CSV.

الفلوس مخزّنة بقروش صحيحة (1 جنيه = 100 قرش)، والأسعار تتجمّد
وقت الحجز.

## التثبيت

لا تثبيت غير Python نفسه:

```bash
git clone https://github.com/el3ssal/IS201-Course-Project.git
cd IS201-Course-Project
python3 --version        # 3.12 أو أحدث
python3 -c "import tkinter; print(tkinter.TkVersion)"   # 8.6
```

على Windows استخدم `python` بدل `python3`.

## التشغيل

```bash
python3 main.py
```

أول تشغيل ينشئ `wedding_hall.db` جنب `main.py` — لا تمسحه أبدًا،
فيه البيانات الحقيقية. لا بيانات تجريبية تلقائيًا؛ جرّب زر
"Load Demo Data" من لوحة التحكم.

## الاختبارات

```bash
python3 test_console.py
```

الناتج المتوقع: `13/13 tests passed. ALL TESTS PASSED`

## نظرة على قاعدة البيانات

ثمانية جداول (التصميم الكامل في `documentation/DATABASE_DESIGN.md`،
ومخططا ERD والربط في `documentation/diagrams/erd/` و
`documentation/diagrams/mapping/`):

| الجدول | الغرض |
|---|---|
| `customers` | سجلات العملاء؛ رقم التليفون فريد بعد التنظيف |
| `halls` | القاعات بسعتها وسعرها الأساسي وحالتها |
| `packages` | باقات المناسبات وعدد الضيوف والحد الأدنى للمدة |
| `services` | خدمات إضافية، `per_event` أو `per_guest` |
| `package_services` | خدمات كل باقة (Many-to-Many) |
| `bookings` | الحجوزات بأسعار مجمّدة وقت الحجز |
| `booking_services` | خدمات مدفوعة إضافية على الحجز بأسعار مجمّدة |
| `payments` | مدفوعات append-only |

المفاتيح الخارجية مفعّلة (`PRAGMA foreign_keys = ON`)، وكل SQL
بمعاملات، وإنشاء الحجز داخل معاملة `BEGIN IMMEDIATE` واحدة.

## هيكل المشروع

```text
main.py            # نقطة الدخول — يربط الطبقات (نمط TA)
gui.py             # طبقة العرض في ملف واحد (7 شاشات)
database.py        # قاعدة SQLite والمعاملات
models.py          # الأصناف وValidationError
service.py         # منطق الأعمال (تسعير، إتاحة، مدفوعات)
schema.sql         # جداول الإنشاء الثمانية
test_console.py    # اختبارات الكونسول (بدون فتح شباك)
documentation/     # المتطلبات وتصميم القاعدة والمخططات
```

المعمارية ثلاث طبقات: الواجهة تنادي طبقة الخدمات، والخدمات تنادي
طبقة قاعدة البيانات، والأخطاء تصعد كـ `ValidationError`. الواجهة لا
تكتب SQL وطبقة الخدمات لا تستورد Tkinter.

## لقطات الشاشة

لقطات حقيقية من التطبيق ببيانات تجريبية:

![is201-02-customers](assets/screenshots/is201-02-customers.png)
![is201-03-halls](assets/screenshots/is201-03-halls.png)
![is201-04-packages-services](assets/screenshots/is201-04-packages-services.png)
![is201-05-bookings](assets/screenshots/is201-05-bookings.png)
![is201-06-payments](assets/screenshots/is201-06-payments.png)
![is201-07-search-reports](assets/screenshots/is201-07-search-reports.png)

## حدود معروفة

- بيانات العملاء نص عادي في ملف SQLite المحلي، بدون تشفير، ولا
  أرقام قومية مخزّنة أصلًا في هذه النسخة.
- لا تسجيل دخول — مستخدم واحد على جهاز واحد (خارج النطاق المعتمد).
- لا عروض أسعار أو عقود أو أقساط أو استرداد أو إشعارات أو
  نسخ احتياطي/استعادة داخل التطبيق.
- أسئلة المدرّس المفتوحة A-01 إلى A-03 ورسوم الإلغاء وعدم
  الحضور لسه محتاجة تأكيد المالك.

## الفريق

ستة طلاب بكلية الحاسبات والذكاء الاصطناعي، جامعة بنها. كل عضو
يدرس ويفهم التطبيق كله؛ لا ملكية دائمة لوحدة معينة.

## الترخيص

مرخّص تحت أيٍّ من

- Apache License, Version 2.0 ([LICENSE-APACHE](LICENSE-APACHE))
- MIT license ([LICENSE-MIT](LICENSE-MIT))

حسب اختيارك.
