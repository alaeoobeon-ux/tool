# دليل النشر والبناء على GitHub لنظام Windows (Phase 9 Pro)

## 1. رفع المشروع إلى GitHub
فك ضغط الأرشيف ثم نفّذ الأوامر التالية داخل مجلد `ayoub-service-tool`:

```bat
git init
git branch -M main
git add .
git commit -m "Release Phase 9 Pro: frozen EXE fixes, strict CSP, AR/EN UI & open-source operations"
git remote add origin https://github.com/<USERNAME>/<REPO_NAME>.git
git push -u origin main
```

## 2. البناء التلقائي لنسخة Windows `.exe`
بمجرد الرفع إلى فرع `main` (أو تشغيل المسار يدوياً من تبويب **Actions**):
1. يعمل مسار **Test & Build Ayoub Service Tool (Windows EXE)** على بيئة `windows-latest`.
2. يتم فحص الكود وتشغيل جميع الاختبارات الأمنية والوحدوية (`42` اختباراً).
3. يتم بناء `Ayoub_Service_Tool.exe` مع الأيقونة وبيانات الإصدار (`version_info.txt`).
4. يتم تجهيز حزمة محمولة `Ayoub_Service_Tool_Windows_Portable.zip` وملف البصمات `SHA256SUMS.txt` ورفعها كـ Artifacts.

## 3. إنشاء إصدار رسمي (GitHub Release) تلقائياً
لإنشاء إصدار رسمي على صفحة **Releases** في GitHub مرفقاً بملف `.exe` و`.zip` و`SHA256SUMS.txt`:

```bat
git tag v9.0.0
git push origin v9.0.0
```

## 4. ملاحظات تشغيل نسخة Windows المحمولة
- ضع الأدوات مفتوحة المصدر الرسمية داخل مجلد `tools/` بجوار `Ayoub_Service_Tool.exe` (راجع `tools/README_TOOLS.txt`).
- يتم حفظ اللقطات (`captures/`) والنسخ الاحتياطية (`backups/`) بشكل دائم بجوار ملف `.exe` تلقائياً (وليس داخل مجلد مؤقت).
- يتطلب PyWebView وجود **Microsoft Edge WebView2 Runtime** (مثبّت افتراضياً على Windows 10/11).
