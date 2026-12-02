# Katılımcı bilgilendirme ve onam metni (Türkçe) — TASLAK, KULLANILMAZ

> **Proje sahibinin incelemesi için taslak (Issue #35).** Göndermeyin, yayımlamayın, imzalatmayın. Hiç kimseyle
> iletişime geçilmedi. `[SAHİP KARARI: ...]` biçimindeki yerler, kullanılmadan önce proje sahibi tarafından karara
> bağlanıp doldurulmalıdır. Hangi veri koruma mevzuatının uygulanacağı **değerlendirilmedi**; hukuki inceleme gerekip
> gerekmediğine proje sahibi karar verir. Bu metin, [İngilizce taslağın](CONSENT_DRAFT_EN.md) karşılığıdır; iki metin
> aynı şeyi söylemelidir. **Bu Türkçe metin bir yapay zekâ aracı tarafından yazıldı ve kullanılmadan önce anadili
> Türkçe olan bir kişi tarafından gözden geçirilmelidir.**

## 1. Proje hakkında

AXIOM, açık kaynaklı ve çevrimdışı çalışan bir veri analizi uygulamasıdır. İsteğe bağlı, yerel bir dil modeli içerir.
Bu model, yazılı bir isteği (örneğin "iki sütun arasındaki korelasyonu göster") bir analiz planına çevirir; hiçbir
hesaplama, kullanıcı planı onaylamadan yapılmaz. Böyle bir sistemin gerçek istekleri ne kadar iyi anladığını ölçmek
için, sistemi geliştirenlerin ya da bir yapay zekâ aracının değil, insanların yazdığı isteklere ihtiyaç vardır.

Proje sahibi ve iletişim: `[SAHİP KARARI: ad veya rol ve iletişim kanalı]`.

## 2. Sizden istenen

`[SAHİP KARARI: bu davette geçerli olan rol(ler)i bırakın]`

- **Yazar:** Size gösterilecek tablo düzenlerine (yalnızca sütun adları) yönelik, Türkçe, İngilizce veya iki dilde kısa
  analiz istekleri yazmak. Pilot için önerilen miktar: bir veya iki oturumda yaklaşık 30 istek; tahmini süre
  `[SAHİP KARARI: saat; pilotta ölçülen sürelerle değiştirilecek]`. [Yazar yönergelerine](AUTHOR_INSTRUCTIONS.md) uyunuz.
- **Değerlendirici (etiketleyici):** Her istek için hangi yanıtların kabul edilebilir olduğunu (belirli bir analiz,
  açıklayıcı bir soru ya da ret) bağımsız olarak kaydetmek. Hiçbir sistem çıktısını görmezsiniz.
- **Hakem veya uzman değerlendirici:** Değerlendiriciler arasındaki anlaşmazlıkları çözmek ya da Türkçe ifadeleri veya
  istatistiksel içeriği gözden geçirmek.

Katılım gönüllüdür. Gerekçe göstermeden istediğiniz zaman bırakabilirsiniz.

## 3. Toplanan ve toplanmayan bilgiler

Toplananlar:

- yazdığınız metin veya verdiğiniz etiketler;
- katkılarınızı birbirine bağlayan takma bir kod (örneğin `A-07`);
- isteğe bağlı olarak sabit bir listeden tek bir rol etiketi (öğrenci, analist, araştırmacı, diğer);
- kaydedilmesine izin verirseniz harcadığınız süre `[SAHİP KARARI: süre kaydı evet/hayır]`.

Verilerde toplanmayanlar: adınız, iletişim bilgileriniz, işvereniniz veya herhangi bir kişisel bilgi. Kodunuz ile
kimliğiniz arasındaki bağlantı (ödeme, atıf veya çekilme için gereklidir) yalnızca proje sahibinde, verilerden ayrı ve
herkese açık deponun dışında tutulur `[SAHİP KARARI: nerede ve ne kadar süreyle]`.

Lütfen hiçbir isteğe gerçek kişisel veri, gerçek isim, gizli şirket bilgisi veya gerçek kayıt **koymayınız**.

## 4. Katkınızın kullanımı

- AXIOM'un istekleri anlama başarısını değerlendirmek için. İstekleriniz üç gruba ayrılır: geliştirme grubu (sistemi
  kurmak ve iyileştirmek için), doğrulama grubu (tasarımlar arasında seçim yapmak için) ve test grubu (mühürlü tutulur
  ve yalnızca önceden kaydedilmiş son ölçüm için kullanılır).
- Eğitimde kullanım: `[SAHİP KARARI: geliştirme grubundaki istekler bir modeli eğitmek veya ince ayar yapmak için
  kullanılabilir mi? evet/hayır]`. Test ve doğrulama gruplarındaki istekler hiçbir zaman eğitimde kullanılmaz.
- Yayımlama: `[SAHİP KARARI: örneğin geliştirme istekleri CC BY 4.0 lisansıyla yayımlanır (protokoldeki öneri); test
  istekleri son kullanımlarına kadar yayımlanmaz, sonra yayımlanır veya gizli tutulur]`.
- Atıf: `[SAHİP KARARI: isterseniz adınızla listelenir / listelenmez / sizin tercihiniz]`.
- Katkılarınız *sizi* değerlendirmek için kullanılmaz.

## 5. Ücret

`[SAHİP KARARI: tutar ve biçim ya da ücret olmadığına dair açık bir ifade]`. Bu taslak ücretsiz emek varsaymaz.

## 6. Çekilme

Dondurma tarihinden `[SAHİP KARARI: tarih veya olay]` önce istediğiniz zaman çekilebilirsiniz; bu durumda tüm
katkılarınız silinir. Dondurmadan sonra gruplar sabitlenir ve parmak izleri (hash değerleri) yayımlanır; bu nedenle
öğe çıkarmak kayıtlı bir ölçümü değiştirir. Bu tarihten sonra: `[SAHİP KARARI: örneğin katkılarınız sonraki tüm
sürümlerden ve yayınlardan çıkarılır ve değişiklik kaydedilir, ancak bunlarla daha önce hesaplanmış sonuçlar yeniden
hesaplanmaz]`.

## 7. Sizden rica edilen gizlilik

Testin adil kalması için lütfen:

- isteklerinizi yazmak, çevirmek veya yeniden ifade etmek için ChatGPT, Claude veya başka bir yapay zekâ aracı
  kullanmayınız;
- isteklerinizi veya etiketlerinizi diğer katılımcılarla paylaşmayınız ve yayımlamayınız;
- katılımınız süresince AXIOM'un kaynak koduna, kurallarına veya eğitim verilerine bakmayınız.

## 8. Riskler ve yararlar

Risklerin küçük olması beklenir: harcanan zaman ve yazdığınız bir isteğin yukarıdaki lisansla herkese açık hâle gelme
olasılığı. `[SAHİP KARARI: ücret / atıf]` dışında doğrudan bir yararı yoktur.

## 9. Sorular ve şikâyetler

`[SAHİP KARARI: iletişim kanalı; bağımsız bir iletişim noktası olup olmadığı]`.

## 10. Onam

Lütfen kabul ettiğiniz her ifadeyi işaretleyiniz. İşaretlenmemiş bir kutu, katılmayacağınız anlamına gelir.

- [ ] Bu bilgileri okudum ve soru sorma fırsatım oldu.
- [ ] Şu rolde katılmayı kabul ediyorum: `[rol]`.
- [ ] Katkılarımın 4. bölümde açıklandığı biçimde, `[lisans]` lisansıyla kullanılmasını kabul ediyorum.
- [ ] 6. bölümde açıklandığı biçimde çekilebileceğimi anlıyorum.
- [ ] İsteklerime gerçek kişisel veya gizli bilgi koymayacağım.
- [ ] İsteklerimi yazmak veya yeniden ifade etmek için yapay zekâ araçları kullanmayacağım.

Takma kod (proje sahibi doldurur): `______`   Tarih: `______`

İmzalı veya işaretlenmiş form proje sahibinde, deponun dışında saklanır. Veri kartında yalnızca onam kaydının
tanımlayıcısı ve tarihi yer alır.
