# Yöntem kartı: korelasyon matrisi (`relate.corr_matrix`)

- Yöntem kimliği: `relate.corr_matrix` · plan etiketi `corr_matrix` (`axiom.plan/1`) · sonuç bloğu `axiom.result.corr_matrix/1`
- Kayıt: `axiom.method-registry/1` (`src/axiom/method_registry.py`)
- Karar: [ADR 0023](../decisions/0023-correlation-matrix.md) · Doğrulama: [EXP-014](../evidence/experiments/EXP-014-corr-matrix-validation/)
- **Uzman incelemesi: bekliyor.** Bu yöntemi ve bu kartı bağımsız bir istatistikçi incelemedi. Buradaki hiçbir ifade
  uzman onaylı bilimsel bir iddia değildir.

Bu kart İngilizce kartın ([relate.corr_matrix.en.md](relate.corr_matrix.en.md)) çevirisidir; iki metin ayrıştığında
İngilizce metin esas alınır.

## Ne hesaplar

Seçilen 2 ile 64 arasındaki farklı sayısal sütunun her çifti için Pearson ya da Spearman korelasyon katsayısını,
sütunların seçildiği sırayla kare bir matris olarak verir. Köşegen dışındaki her hücre, İlişki (Relate) işlemiyle
aynı çekirdekle (`axiom.kernels.correlate`) ve yalnızca o hücrenin kendi satırlarıyla hesaplanır.

- **Pearson**, iki sütun arasındaki doğrusal ilişkiyi betimler.
- **Spearman**, sıraların Pearson korelasyonudur (REF-015); eşit değerler sıralarının ortalamasını alır (REF-007).
  Monoton ilişkiyi betimler. Çiftli politikada sıralar her çift için, yalnızca o çiftin satırlarında yeniden
  hesaplanır; R de çiftli tamlıkta böyle yapar (REF-015).

Yöntem (`pearson` ya da `spearman`) ve eksik değer politikası planın **zorunlu alanlarıdır**. Varsayılan yoktur.

## Eksik değerler

- **Çiftli (pairwise)**: her hücre, iki sütununda da değer bulunan satırları kullanır. Bu nedenle hücreler farklı
  satırları betimleyebilir ve her hücre için satır sayısı `n` raporlanır. R kılavuzu, çiftli tamlığın pozitif yarı
  tanımlı olmayan bir matris ve hiç tam satırı olmayan çiftler için eksik hücreler verebileceğini belirtir (REF-015).
- **Liste bazlı (listwise)**: yalnızca seçilen her sütunda değeri olan satırlar kullanılır; her hücre aynı satırları
  kullanır. Sonuç, kullanılan ve dışlanan satır sayısını ve dışlanan satırların sıra numaralarını (sınırlı) verir.

Salt okunur uygunluk önizlemesi bu sayıları çalıştırmadan önce gösterir.

## Tanımsız hücreler

Bir hücre 0 olarak değil, gerekçesiyle birlikte boş (null) olarak raporlanır:

| Gerekçe | Kural (İlişki işlemiyle aynı, ADR 0004) |
|---|---|
| `insufficient_data` | iki değeri de olan 3'ten az satır |
| `constant_input` | bir sütun, hücrenin satırlarında sabit |
| `near_constant_input` | yalnızca Pearson: tam ikinin kuvveti ölçeklemesinden sonra bir sütunun yayılımı büyüklüğünün en çok 2^-40 katı |

Köşegen, sütun tek başına aynı kurallardan geçtiğinde tam olarak 1'dir; aksi hâlde o gerekçeyle boştur. Değer, sayı ve
gerekçe matrisleri tam olarak simetriktir.

## Tanılama: en küçük özdeğer

Yalnızca her hücresi tanımlı çiftli bir matris için AXIOM, en küçük özdeğeri `numpy.linalg.eigvalsh` ile hesaplar
(LAPACK `_syevd`, özdeğerler artan sırada; REF-079) ve onu `tol = p * 1e-12 + p^2 * 2^-52 * ||A||_F` toleransıyla
karşılaştırır:

- `-tol` altında: `negative_eigenvalue_beyond_tolerance` (matris pozitif yarı tanımlı değil), bir uyarıyla;
- `±tol` içinde: `inconclusive_within_tolerance`;
- `tol` üstünde: `no_negative_eigenvalue_beyond_tolerance`.

AXIOM yaklaşık bir özdeğerden bir matrisin pozitif yarı tanımlı *olduğunu* asla söylemez ve matrisi asla onarmaz.
Tanılama şu durumlarda, bir gerekçeyle ve şu sırayla hesaplanmaz:

1. herhangi bir hücre tanımsızsa, her iki politika için (`matrix_has_undefined_cells`): boş hücresi olan matris tam bir
   korelasyon matrisi değildir, bu yüzden hakkında bir şey söylenmez;
2. matris liste bazlıysa ve her hücre tanımlıysa (`listwise_psd_in_exact_arithmetic`): hücreleri aynı satırların
   korelasyonlarıdır, tam aritmetikte pozitif yarı tanımlıdır;
3. özdeğer sonlu değilse ya da hesap yakınsamıyorsa (`LinAlgError`, numpy'nin belgelediği tek hata; REF-079).

## Sınırlamalar

- Korelasyon nedensellik değildir. Başka değişkenlere göre düzeltme yapılmaz.
- p-değeri, güven aralığı, anlamlılık işareti ya da çoklu karşılaştırma düzeltmesi hesaplanmaz. `p` sütunlu bir
  matriste `p(p-1)/2` çift vardır ve birçok çiftin en güçlüsü tesadüfen büyük olabilir.
- Pearson yalnızca doğrusal, Spearman yalnızca monoton ilişkiyi ölçer; güçlü ama monoton olmayan bir ilişki 0'a yakın
  bir katsayı verebilir.
- Çiftli hücreler farklı satırları betimleyebilir. Değerleri doğrudan karşılaştırılamaz ve matrisin geçerli bir
  korelasyon matrisi olması gerekmez.
- Liste bazlı silme birçok satırı dışarıda bırakabilir; yalnızca tam satırları betimler.
- Spearman'da eşit değerlerin sıraları ortalanır; çok sayıda eşitlik katsayının neyi betimlediğini değiştirir.
- İş yükü sınırlıdır (`n_rows * p(p+1)/2 * w <= 200.000.000`; Pearson için `w = 1`, Spearman için
  `1 + ceil(log2(max(n_rows, 2)))`). Sınır geçici bir mühendislik sınırıdır, ölçülmüş bir süre değildir; 64 x 1.000.000
  boyutlu bir matris için hiçbir iddiada bulunulmaz.
- Durdurma bir istektir. Kontrol noktalarında (her hücreden önce, son hücreden sonra ve tanılamadan sonra) dikkate
  alınır; bir çekirdek çağrısının ya da özdeğer çözücünün içinde asla. Çok geç gelen bir istek çalışmanın bitmesine izin
  verir ve sonuç gösterilir. Durdurulan çalışma sonuç bırakmaz.
- Bellek ölçülmedi. Analitik olarak sonuç (`p^2`) artı sütun başına bir varlık maskesi (`p * n`) artı hücre başına
  `O(n)` geçici alandır; sınırlara yakın değerlerde yüzlerce MB'a ulaşabilir.
- Arayüz -1 ile 1 arasında sabit bir renk ölçeğini yalnızca görsel yardım olarak kullanır; gösterilen her sayı saklanan
  değerdir.
- Bir matrisin içgörüleri yalnızca deterministik şablonlardır: AX-01'e hiç sorulmaz ve hipotez üretilmez.

## Doğrulama

EXP-014 (ölçümden önce kayda geçirildi): her hücre için tam rasyonel bir kâhin (mutlak hata en çok 1e-12), İlişki
çekirdeği ve işlemiyle bit düzeyinde eşitlik, tam simetri, bağımsız olarak yeniden sayılan sayılar, metamorfik testler
(permütasyonlar, pozitif afin dönüşümler, monoton dönüşümler, kopyalar), tam çiftli matrisinin özdeğeri -1 olan bir
fikstür ve SciPy ile NumPy çapraz denetimi (REF-010, REF-011); bu denetim bir uyuşmadır, doğruluğun kanıtı değildir.
Ölçümler tek bir Linux x86_64 ortamından ve deponun CI çalışmalarından gelir; ayrıntılar manifesttedir.

## Kaynaklar

- REF-007: Python `statistics.correlation`, sıralı yöntem (eşitlikler ortalanır).
- REF-010, REF-011: SciPy `pearsonr` ve `spearmanr` kılavuzları (yalnızca çapraz denetim).
- REF-015: R `cor` kılavuzu (stats paketi 4.6.0), 2026-12-01'de tamamı okundu.
- REF-079: NumPy `numpy.linalg.eigvalsh` kılavuzu (v2.5), 2026-12-01'de tamamı okundu.
