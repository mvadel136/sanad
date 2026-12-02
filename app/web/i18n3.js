import { STR } from "./i18n.js";

const R3 = {
  ar: {
    exToc: "أقسام هذه الصفحة",
    exNumbersH: "الجريدة بالأرقام", exLifeH: "كيف تتغيّر النصوص", exNetworkH: "كيف ترتبط النصوص", exDecreesH: "طريقتان لترقيم المراسيم",
    exMoreH: "للتعمق أكثر",
    netOpen: (n) => `افتح خريطة النصوص كلها (${n} نص)`,
    netShort: "خريطة النصوص", dirLink: "المؤسسات", subjH: "حسب المجال", subjNote: "قد ينتمي النص الواحد إلى عدة مجالات. الرقم هو عدد النصوص التي هذا مجالها الرئيسي، وتُحسب النسختان العربية والفرنسية كلٌّ على حدة.", subjAll: "كل المجالات وأنواع النصوص", dirGo: "دليل المؤسسات: نصوص كل وزارة وهيئة",
    knowNetFull: ["كل نقطة نص واحد، والنص المنشور في الطبعتين نقطة واحدة. النصوص المرتبطة بغيرها في الوسط، والتي لم نجد لها أي رابط في الحلقة الخارجية حسب سنتها.", "لا يُحسب الرابط إلا إذا ربطناه بالنص الذي يقصده. قد يحيل نص من الحلقة الخارجية إلى نصوص لم نتعرّف عليها.", "في الوسط، مواضع النقاط تقريبية: قرب نقطتين يعني أن بينهما روابط مباشرة أو عبر نصوص أخرى."], aboutLink: "عن سند", howLink: "كيف يعمل سند", exLink: "تمرين المؤسسات", exP: "سيناريو خطأ لنظام ذكاء اصطناعي، تتعامل معه مؤسسات حقيقية خطوة بخطوة، بالقانون النافذ في كل تاريخ.", howP: "من السؤال إلى الجواب، خطوة خطوة، بأرقام حقيقية، وخريطة معاني المواد.",
    about: (V) => ({
      h1: "عن سند", lede: "ما هو سند، وأجوبة الأسئلة التي تتكرر، وكيف تستشهد بنص، وما البيانات المتاحة.", toc: "في هذه الصفحة",
      s: [
        ["what", "ما هو سند", [
          `يجمع سند الجريدة الرسمية الموريتانية من ${V.y0} إلى ${V.y1}، بطبعتيها العربية والفرنسية، ويتيح البحث فيها. يعرض لكل نص صفحته المطبوعة، ويبيّن هل يُفترض أنه ساري المفعول في التاريخ الذي تختاره.`,
          "سند ليس منشورًا رسميًا. النص الذي يُعتدّ به هو المطبوع في الجريدة الرسمية، ولهذا نعرض صورة الصفحة مع كل جواب.",
          `الناشر: ${V.P}. آخر تحديث للبيانات: ${V.date}، الإصدار ${V.v}.`]],
        ["faq", "أسئلة متكررة", [`<dl class="faq">
          <dt>هل سند موقع رسمي؟</dt><dd>لا. الجريدة الرسمية وحدها هي المرجع. كل جواب في سند يحيل إلى الصفحة المطبوعة، فاقرأ النص هناك.</dd>
          <dt>ماذا يعني «يُفترض أنه ساري المفعول»؟</dt><dd>يعني أننا لم نجد في الجريدة الرسمية نصًا يلغيه. قد يكون أُلغي إلغاءً ضمنيًا، والفصل في ذلك للقاضي. <a href="#/glossary">معجم المصطلحات</a></dd>
          <dt>لماذا لا أجد نصًا أبحث عنه؟</dt><dd>بعض العناوين لم تُقرأ جيدًا في الصفحات الممسوحة، وبعض الأعداد ليست في أرشيفنا. جرّب كلمات من العنوان بدل الرقم، أو راجع <a href="#/coverage">الأعداد الناقصة</a>.</dd>
          <dt>هل يستعمل سند الذكاء الاصطناعي؟</dt><dd>البحث وحالة النصوص وصور الصفحات تعمل دون ذكاء اصطناعي. الأجوبة المعدّة مسبقًا كتبها مساعد ذكي، وتحققنا من وجود كل رقم فيها في مصادرها. أما المساعد في صفحة المحادثة فيستعمل نموذجًا لغويًا، ويقول ذلك. <a href="#/method">المنهج والحدود</a></dd>
          <dt>هل يحتاج سند إلى الإنترنت؟</dt><dd>البحث وحالة النصوص والصفحات تعمل كلها على حاسوب واحد دون إنترنت. وحده المساعد يحتاج إلى نموذج لغوي، إن كان مُعدًّا.</dd></dl>`]],
        ["cite", "كيف تستشهد بنص", [
          "استشهد بالجريدة الرسمية، لا بسند: نوع النص ورقمه وتاريخه، ثم عدد الجريدة وتاريخه والصفحة. في صفحة كل نص زرّ ينسخ هذه الصيغة بلغة الطبعة التي نُشر فيها.",
          `لكل نص في سند عنوان ثابت، ولكل صفحة من الجريدة عنوان ثابت كذلك. انسخه من شريط العنوان في المتصفح أو بزرّ نسخ الرابط. مثال: <a href="#/act/ar:loi:17-2004">صفحة مدونة الشغل</a>.`]],
        ["data", "البيانات وإعادة استعمالها", [
          "يقرأ الموقع بياناته من واجهة برمجية محلية تجيب بصيغة JSON، على الخادم نفسه. أهم عناوينها:",
          `<ul class="api">
          <li><code dir="ltr">/api/acts?q=…</code> البحث عن النصوص برقمها أو بكلمات من عنوانها، مع النوع والفترة.</li>
          <li><code dir="ltr">/api/act/{id}</code> نص واحد: حالته ومواده وما طرأ عليه والنصوص التي تحيل إليه.</li>
          <li><code dir="ltr">/api/status/{id}?on=YYYY-MM-DD</code> حالة النص في تاريخ معيّن.</li>
          <li><code dir="ltr">/api/page/{file}/{page}</code> و<code dir="ltr">/api/img/{file}/{page}.webp</code> صفحة من الجريدة: نصها المستخرج وصورتها.</li>
          <li><code dir="ltr">/api/findings</code> الأخطاء المؤكدة في الجريدة.</li>
          <li><code dir="ltr">/api/stats</code> الأرقام المعروضة في الموقع.</li></ul>`,
          "في صفحة الأخطاء زرّ لتنزيل القائمة بصيغة CSV. يحدد الناشر شروط إعادة الاستعمال لاحقًا."]],
        ["access", "سهولة الاستعمال", [
          "نهدف إلى المستوى AA من إرشادات WCAG 2.1. قبل كل إصدار نفحص كل صفحة آليًا بأداة axe-core، بالعربية على الهاتف وبالفرنسية على الحاسوب، ونجرّب التنقل بلوحة المفاتيح.",
          `ما نعرف أنه ناقص:<ul>
          <li>صور الصفحات صور ممسوحة. نصها متاح في تبويب النص المستخرج، وقد يحمل أخطاء القراءة الآلية.</li>
          <li>الرسوم البيانية صور، ولكل منها جدول بأرقامها.</li>
          <li>خريطة النصوص صورة كبيرة، يرافقها ملخص وجدول بالنصوص الأكثر ارتباطًا.</li></ul>`,
          `إن واجهت عائقًا في استعمال الموقع، راسلنا: ${V.M}.`]],
        ["contact", "راسلنا", [
          `لإرسال عدد ناقص من الجريدة، أو للإبلاغ عن خطأ في نص أو في صفحة: ${V.M}. ما الذي تكتبه في رسالتك موضَّح في <a href="#/coverage#send">صفحة الأعداد الناقصة</a>.`,
          `البيانات الشخصية: <a href="#/legal">البيانات الشخصية والإشعار القانوني</a>.`]],
      ],
    }),
  },
  fr: {
    exToc: "Sur cette page",
    exNumbersH: "Le Journal en chiffres", exLifeH: "Comment les textes changent", exNetworkH: "Comment les textes se citent", exDecreesH: "Deux numérotations des décrets",
    exMoreH: "Pour aller plus loin",
    netOpen: (n) => `Ouvrir la carte de tous les textes (${n} textes)`,
    netShort: "Carte des textes", dirLink: "Institutions", subjH: "Par domaine", subjNote: "Un texte peut relever de plusieurs domaines. Le nombre est celui des textes dont c'est le domaine principal ; les versions arabe et française comptent chacune.", subjAll: "Tous les domaines et les sortes de textes", dirGo: "Annuaire des institutions : les textes de chaque ministère et organisme",
    knowNetFull: ["Chaque point est un texte ; un texte publié dans les deux éditions est un seul point. Les textes reliés à d'autres sont au centre ; ceux pour lesquels nous n'avons trouvé aucun lien forment l'anneau extérieur, rangés par année.", "Un lien ne compte que si nous l'avons relié au bon texte. Un texte de l'anneau peut renvoyer à des textes que nous n'avons pas reconnus.", "Au centre, la position des points est approximative : deux points proches sont reliés directement ou par d'autres textes."], aboutLink: "À propos de Sanad", howLink: "Comment Sanad cherche", exLink: "Exercice des institutions", exP: "Un scénario d'erreur d'un système d'IA, traité étape par étape par de vraies institutions, avec le droit en vigueur à chaque date.", howP: "De la question à la réponse, étape par étape, avec les vrais chiffres, et la carte du sens des articles.",
    about: (V) => ({
      h1: "À propos de Sanad", lede: "Ce qu'est Sanad, les questions qu'on nous pose, comment citer un texte et quelles données sont disponibles.", toc: "Sur cette page",
      s: [
        ["what", "Ce qu'est Sanad", [
          `Sanad réunit le Journal officiel de Mauritanie de ${V.y0} à ${V.y1}, en arabe et en français, et permet d'y chercher. Pour chaque texte, il montre la page imprimée et indique si le texte est présumé en vigueur à la date que vous choisissez.`,
          "Sanad n'est pas une publication officielle. Seul le texte imprimé au Journal officiel fait foi : c'est pourquoi chaque réponse montre l'image de la page.",
          `Éditeur : ${V.P}. Données mises à jour le ${V.date}, version ${V.v}.`]],
        ["faq", "Questions fréquentes", [`<dl class="faq">
          <dt>Sanad est-il un site officiel ?</dt><dd>Non. Seul le Journal officiel fait foi. Chaque réponse de Sanad renvoie à la page imprimée : lisez le texte sur cette page.</dd>
          <dt>Que veut dire « présumé en vigueur » ?</dt><dd>Nous n'avons trouvé dans le Journal officiel aucun texte qui l'abroge. Il a pu être abrogé de façon implicite, et c'est au juge d'en décider. <a href="#/glossary">Glossaire</a></dd>
          <dt>Pourquoi je ne trouve pas un texte ?</dt><dd>Certains titres sont illisibles sur les pages scannées, et quelques numéros du Journal manquent à nos archives. Essayez des mots du titre plutôt que le numéro, ou consultez les <a href="#/coverage">numéros manquants</a>.</dd>
          <dt>Sanad utilise-t-il l'intelligence artificielle ?</dt><dd>La recherche, le statut des textes et les images des pages fonctionnent sans IA. Les réponses préparées ont été rédigées par un assistant IA, et nous avons retrouvé chacun de leurs chiffres dans leurs sources. L'assistant de la page de conversation, lui, utilise un modèle de langage, et le dit. <a href="#/method">Méthode et limites</a></dd>
          <dt>Sanad a-t-il besoin d'internet ?</dt><dd>La recherche, le statut et les pages fonctionnent sur un seul ordinateur, sans internet. Seul l'assistant fait appel à un modèle de langage, quand il est configuré.</dd></dl>`]],
        ["cite", "Citer un texte", [
          "Citez le Journal officiel, pas Sanad : le type, le numéro et la date du texte, puis le numéro du Journal, sa date et la page. Sur la page de chaque texte, un bouton copie cette référence dans la langue de l'édition qui l'a publié.",
          `Chaque texte a une adresse fixe dans Sanad, et chaque page du Journal aussi. Copiez-la dans la barre d'adresse ou avec le bouton qui copie le lien. Exemple : <a href="#/act/fr:loi:17-2004">la page du Code du travail</a>.`]],
        ["data", "Données et réutilisation", [
          "Le site lit ses données dans une interface locale qui répond en JSON, sur le même serveur. Voici les adresses principales :",
          `<ul class="api">
          <li><code dir="ltr">/api/acts?q=…</code> chercher des textes par numéro ou par mots du titre, avec le type et la période.</li>
          <li><code dir="ltr">/api/act/{id}</code> un texte : son statut, ses articles, ce qui l'a modifié et les textes qui y renvoient.</li>
          <li><code dir="ltr">/api/status/{id}?on=AAAA-MM-JJ</code> le statut d'un texte à une date donnée.</li>
          <li><code dir="ltr">/api/page/{file}/{page}</code> et <code dir="ltr">/api/img/{file}/{page}.webp</code> une page du Journal : son texte lu automatiquement et son image.</li>
          <li><code dir="ltr">/api/findings</code> les erreurs confirmées dans le Journal.</li>
          <li><code dir="ltr">/api/stats</code> les chiffres affichés sur le site.</li></ul>`,
          "Sur la page des erreurs, un bouton télécharge la liste au format CSV. Les conditions de réutilisation seront fixées par l'éditeur."]],
        ["access", "Accessibilité", [
          "Nous visons le niveau AA des règles WCAG 2.1. Avant chaque version, nous contrôlons chaque page avec l'outil axe-core, en arabe sur téléphone et en français sur ordinateur, et nous parcourons le site au clavier.",
          `Ce que nous savons incomplet :<ul>
          <li>Les pages du Journal sont des images scannées. Leur texte est disponible dans l'onglet du texte lu automatiquement, qui peut contenir des erreurs de lecture.</li>
          <li>Les graphiques sont des images ; chacun a un tableau de ses chiffres.</li>
          <li>La carte des textes est une grande image ; un résumé et un tableau des textes les plus reliés l'accompagnent.</li></ul>`,
          `Si quelque chose vous empêche d'utiliser le site, écrivez-nous : ${V.M}.`]],
        ["contact", "Nous écrire", [
          `Pour envoyer un numéro manquant du Journal, ou signaler une erreur dans un texte ou sur une page : ${V.M}. Ce qu'il faut mettre dans le courriel est expliqué sur <a href="#/coverage#send">la page des numéros manquants</a>.`,
          `Données personnelles : <a href="#/legal">Données personnelles et mentions légales</a>.`]],
      ],
    }),
  },
  en: {
    exToc: "On this page",
    exNumbersH: "The Gazette in numbers", exLifeH: "How texts change", exNetworkH: "How texts cite each other", exDecreesH: "Two ways of numbering decrees",
    exMoreH: "Go further",
    netOpen: (n) => `Open the map of all texts (${n} texts)`,
    netShort: "Map of texts", dirLink: "Institutions", subjH: "By subject", subjNote: "A text can belong to several subjects. The number counts the texts whose main subject it is; the Arabic and French versions each count.", subjAll: "All subjects and kinds of texts", dirGo: "Directory of institutions: the texts of each ministry and public body",
    knowNetFull: ["Each dot is one text; a text published in both editions is one dot. Texts linked to others sit in the centre; those for which we found no link form the outer ring, by year.", "A link counts only if we matched it to the right text. A text in the ring may still refer to texts we did not recognise.", "In the centre, dot positions are approximate: two close dots are linked directly or through other texts."], aboutLink: "About Sanad", howLink: "How Sanad works", exLink: "Institutions exercise", exP: "An AI-system error scenario, handled step by step by real institutions, with the law in force on each date.", howP: "From the question to the answer, step by step, with real numbers, and the map of what the articles mean.",
    about: (V) => ({
      h1: "About Sanad", lede: "What Sanad is, the questions people ask, how to cite a text and what data is available.", toc: "On this page",
      s: [
        ["what", "What Sanad is", [
          `Sanad brings together Mauritania's Official Gazette from ${V.y0} to ${V.y1}, in Arabic and French, and lets you search it. For each text it shows the printed page and tells you whether the text is presumed in force on the date you choose.`,
          "Sanad is not an official publication. Only the text printed in the Official Gazette is authoritative, which is why every answer shows the image of the page.",
          `Publisher: ${V.P}. Data updated on ${V.date}, version ${V.v}.`]],
        ["faq", "Common questions", [`<dl class="faq">
          <dt>Is Sanad an official site?</dt><dd>No. Only the Official Gazette is authoritative. Every answer in Sanad links to the printed page: read the text there.</dd>
          <dt>What does "presumed in force" mean?</dt><dd>We found no text in the Gazette that repeals it. It may still have been repealed implicitly, and that is for a judge to decide. <a href="#/glossary">Glossary</a></dd>
          <dt>Why can't I find a text?</dt><dd>Some headings could not be read on the scanned pages, and a few issues are missing from our archive. Try words from the title instead of the number, or check the <a href="#/coverage">missing issues</a>.</dd>
          <dt>Does Sanad use artificial intelligence?</dt><dd>Search, the status of texts and the page images work without AI. The prepared answers were written by an AI assistant, and we found every number in them in their sources. The assistant on the chat page uses a language model, and says so. <a href="#/method">Method and limits</a></dd>
          <dt>Does Sanad need the internet?</dt><dd>Search, status and pages all run on one computer with no internet. Only the assistant calls a language model, when one is set up.</dd></dl>`]],
        ["cite", "How to cite a text", [
          "Cite the Official Gazette, not Sanad: the type, number and date of the text, then the issue of the Gazette, its date and the page. On each text's page, a button copies this reference in the language of the edition that published it.",
          `Every text has a fixed address in Sanad, and so does every page of the Gazette. Copy it from the address bar or with the button that copies the link. Example: <a href="#/act/fr:loi:17-2004">the page of the Labour Code</a>.`]],
        ["data", "Data and reuse", [
          "The site reads its data from a local interface that answers in JSON, on the same server. The main addresses:",
          `<ul class="api">
          <li><code dir="ltr">/api/acts?q=…</code> find texts by number or by words from the title, with type and period.</li>
          <li><code dir="ltr">/api/act/{id}</code> one text: its status, its articles, what changed it and the texts that refer to it.</li>
          <li><code dir="ltr">/api/status/{id}?on=YYYY-MM-DD</code> the status of a text on a given date.</li>
          <li><code dir="ltr">/api/page/{file}/{page}</code> and <code dir="ltr">/api/img/{file}/{page}.webp</code> a page of the Gazette: its machine-read text and its image.</li>
          <li><code dir="ltr">/api/findings</code> the confirmed errors in the Gazette.</li>
          <li><code dir="ltr">/api/stats</code> the numbers shown on the site.</li></ul>`,
          "On the errors page, a button downloads the list as CSV. The publisher will set the terms of reuse."]],
        ["access", "Accessibility", [
          "We aim for level AA of WCAG 2.1. Before each version we check every page with the axe-core tool, in Arabic on a phone and in French on a desktop, and we go through the site with the keyboard.",
          `What we know is incomplete:<ul>
          <li>The Gazette pages are scanned images. Their text is in the tab with the machine-read text, which can contain reading errors.</li>
          <li>Charts are images; each one has a table of its numbers.</li>
          <li>The map of texts is a large image; a summary and a table of the most connected texts come with it.</li></ul>`,
          `If something stops you from using the site, write to us: ${V.M}.`]],
        ["contact", "Contact", [
          `To send a missing issue of the Gazette, or to report an error in a text or on a page: ${V.M}. What to put in your email is explained on <a href="#/coverage#send">the missing issues page</a>.`,
          `Personal data: <a href="#/legal">Personal data and legal notice</a>.`]],
      ],
    }),
  },
};
for (const l of ["ar", "fr", "en"]) STR[l].v3 = R3[l];
export { R3 };
