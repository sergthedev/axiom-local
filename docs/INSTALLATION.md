# AXIOM Studio 0.2.0 (research preview) — installation guide / Kurulum kılavuzu

English first, Türkçe aşağıda (see [Türkçe](#türkçe)).

> **Experimental research preview.** AXIOM Studio is not a production or certified product. It is ad-hoc signed and
> **not notarized**, so macOS will warn you the first time you open it. It runs on **Apple Silicon Macs only**
> (M1 or later). There is no Windows or Intel Mac version.

## What you need

| | AXIOM Studio (analysis only) | AX-01 model pack (optional, natural-language requests) |
|---|---|---|
| Mac | Apple Silicon (arm64), macOS 13 or later | Apple Silicon, **macOS 26 or later** (the bundled MLX runtime is built for it) |
| Disk | about 0.3 GB | about 4.4 GB extracted (3.4 GB download), about 4.4 GB more in AXIOM's data folder |
| Memory | any Apple Silicon Mac | 16 GB recommended. AXIOM stops AX-01 if it exceeds 10 GB of model memory. Smaller Macs are untested |
| Internet | only to download | only to download. AXIOM never connects to the internet while running |

AXIOM Studio works without the model pack: you can always choose the analysis yourself (**Manual** mode) or use
**Rules** mode. AX-01 only *proposes* a plan, and you must confirm every plan.

## 1. Install AXIOM Studio

1. Download `AXIOM-Studio-arm64.zip` from the release page and check it against `SHA256SUMS.txt` (optional):
   `shasum -a 256 AXIOM-Studio-arm64.zip`.
2. Double-click the ZIP to extract `AXIOM Studio.app`.
3. Drag `AXIOM Studio.app` into the **Applications** folder.
4. Open it. If macOS says it cannot verify the app: open **System Settings → Privacy & Security**, scroll to the
   Security section, click **Open Anyway** next to AXIOM Studio and confirm with your password. (On older macOS you can
   right-click the app and choose **Open**.) Do this only for the file you downloaded from this project's release page.
   Do not turn off Gatekeeper or any other macOS protection.
5. After a short intro, the workspace appears. The status bar shows **Backend: Ready** and **AX-01 Not installed**.

## 2. Try it without the model

1. Click **Use the synthetic example** (or open `demo_turkiye_ornek.csv` from the release; both are invented data).
2. Confirm how the file is read (encoding, delimiter, decimal mark, column types).
3. Open **Analysis**, choose a method (Inspect, Relate, Compare, Cluster or Correlation matrix), then **Review plan**
   and **Run analysis**. Nothing is computed until you confirm.

## 3. Install the AX-01 model pack (optional)

1. Download `AX-01-model-pack-0.1.0.zip` (about 3.4 GB) from the AX-01 page linked on the release page.
2. Double-click the ZIP to extract it. You get a folder `AX-01-model-pack-0.1.0` that contains a folder **`ax01-pack`**.
3. **Remove the download flag from that folder** (macOS blocks the pack's bundled Python otherwise; the load then fails).
   Open Terminal and run, with the path where you extracted it:
   ```bash
   xattr -dr com.apple.quarantine ~/Downloads/AX-01-model-pack-0.1.0
   ```
   This changes only that folder. If you download the pack with a command-line tool instead of a browser, the flag is not
   set and this step is not needed.
4. Open AXIOM Studio → **Settings → AX-01 → Install model pack…** and select the folder **`ax01-pack`** (the one that
   contains `manifest.json`), not its parent.
5. Wait while AXIOM checks every file against pinned SHA-256 values. The status becomes **Installed, not loaded**.
6. Press **Load AX-01** (or restart AXIOM Studio: by default it loads AX-01 automatically once after start). Loading takes
   about 10–20 seconds. **Ready** in the status bar means the files and the model verified, not that the model is accurate.
7. Open **Analysis → AX-01**, describe the analysis in English or Turkish and press **Ask AX-01**. You will see the
   Guard preview of exactly what would run; press **Run analysis** to confirm or **Discard plan**.

You can delete the downloaded pack folder after installing; AXIOM keeps its own copy.

## Troubleshooting

- **"AXIOM Studio can't be opened" / unverified developer:** see step 4 above. The app is intentionally not notarized.
- **The app does not start on an Intel Mac or Windows PC:** not supported.
- **Not enough storage or memory:** free about 10 GB before installing the pack. If AX-01 stops with a *memory or
  system limit* message, quit other apps and use **Load AX-01** again, or continue in Manual or Rules mode.
- **Model pack not recognized:** select the folder that directly contains `manifest.json`, `model`, `adapter` and `runtime`.
  If AXIOM reports a verification problem, download the ZIP again and compare its SHA-256 with `SHA256SUMS`.
- **AX-01 "Stopped with an error" right after loading:** run the `xattr` command from step 3 on the extracted folder,
  remove the pack in Settings and install it again.
- **AX-01 answers "needs more detail" or proposes something you did not mean:** this is expected sometimes (see the
  limitations in the model card). Rephrase, switch to **Rules**, or build the analysis in **Manual** mode. Never run a
  plan you have not read.
- **Where is my data?** Results, Passports and the model pack are stored on this Mac only, under
  `~/Library/Application Support/dev.axiom-local.studio/`.

---

## Türkçe

> **Deneysel araştırma önizlemesi.** AXIOM Studio üretim düzeyinde veya sertifikalı bir ürün değildir. Geçici (ad hoc)
> imzalıdır ve **noter onaylı (notarized) değildir**; macOS ilk açılışta uyarı verir. Yalnızca **Apple Silicon Mac'lerde**
> (M1 ve üstü) çalışır. Windows veya Intel Mac sürümü yoktur.

### Gerekenler

| | AXIOM Studio (yalnızca analiz) | AX-01 model paketi (isteğe bağlı, doğal dille istek) |
|---|---|---|
| Mac | Apple Silicon (arm64), macOS 13 veya üstü | Apple Silicon, **macOS 26 veya üstü** (paketteki MLX çalışma ortamı bunun için derlenmiştir) |
| Disk | yaklaşık 0,3 GB | açıldığında yaklaşık 4,4 GB (indirme 3,4 GB); AXIOM'un veri klasöründe ayrıca yaklaşık 4,4 GB |
| Bellek | herhangi bir Apple Silicon Mac | 16 GB önerilir. Model belleği 10 GB'ı aşarsa AXIOM AX-01'i durdurur. Daha küçük Mac'ler denenmemiştir |
| İnternet | yalnızca indirmek için | yalnızca indirmek için. AXIOM çalışırken internete bağlanmaz |

AXIOM Studio model paketi olmadan da çalışır: analizi kendiniz seçebilir (**Manual**) veya **Rules** modunu
kullanabilirsiniz. AX-01 yalnızca plan *önerir*; her planı sizin onaylamanız gerekir.

### 1. AXIOM Studio'yu kurun

1. Sürüm sayfasından `AXIOM-Studio-arm64.zip` dosyasını indirin; isterseniz `SHA256SUMS.txt` ile karşılaştırın:
   `shasum -a 256 AXIOM-Studio-arm64.zip`.
2. ZIP'e çift tıklayarak `AXIOM Studio.app` uygulamasını çıkarın.
3. `AXIOM Studio.app` dosyasını **Applications (Uygulamalar)** klasörüne sürükleyin.
4. Açın. macOS uygulamayı doğrulayamadığını söylerse: **Sistem Ayarları → Gizlilik ve Güvenlik** bölümünde Güvenlik
   kısmına inin, AXIOM Studio yanındaki **Yine de Aç (Open Anyway)** düğmesine basın ve parolanızla onaylayın. (Eski
   macOS'ta uygulamaya sağ tıklayıp **Aç** seçebilirsiniz.) Bunu yalnızca bu projenin sürüm sayfasından indirdiğiniz
   dosya için yapın. Gatekeeper'ı veya başka bir macOS korumasını kapatmayın.
5. Kısa bir açılış animasyonundan sonra çalışma alanı görünür. Durum çubuğunda **Backend: Ready** ve **AX-01 Not
   installed** yazar.

### 2. Model olmadan deneyin

1. **Use the synthetic example** düğmesine basın (veya sürümdeki `demo_turkiye_ornek.csv` dosyasını açın; ikisi de
   uydurma veridir).
2. Dosyanın nasıl okunacağını onaylayın (kodlama, ayraç, ondalık işareti, sütun türleri).
3. **Analysis** bölümünde bir yöntem seçin (Inspect, Relate, Compare, Cluster veya Correlation matrix), sonra **Review
   plan** ve **Run analysis**. Siz onaylamadan hiçbir şey hesaplanmaz.

### 3. AX-01 model paketini kurun (isteğe bağlı)

1. AX-01 sayfasından (sürüm sayfasında bağlantısı vardır) `AX-01-model-pack-0.1.0.zip` dosyasını indirin (yaklaşık 3,4 GB).
2. ZIP'e çift tıklayarak açın. İçinde **`ax01-pack`** klasörü bulunan `AX-01-model-pack-0.1.0` klasörünü alırsınız.
3. **Bu klasörden indirme işaretini kaldırın** (aksi halde macOS paketin Python'unu engeller ve model yüklenemez).
   Terminal'i açıp, paketi çıkardığınız yolla şu komutu çalıştırın:
   ```bash
   xattr -dr com.apple.quarantine ~/Downloads/AX-01-model-pack-0.1.0
   ```
   Bu yalnızca o klasörü etkiler. Paketi tarayıcı yerine komut satırı aracıyla indirirseniz işaret konmaz ve bu adım gerekmez.
4. AXIOM Studio'yu açın → **Settings → AX-01 → Install model pack…** ve **`ax01-pack`** klasörünü seçin (içinde
   `manifest.json` bulunan klasör; üst klasör değil).
5. AXIOM her dosyayı sabitlenmiş SHA-256 değerleriyle doğrularken bekleyin. Durum **Installed, not loaded** olur.
6. **Load AX-01** düğmesine basın (veya AXIOM Studio'yu yeniden başlatın: varsayılan olarak açılıştan sonra bir kez
   otomatik yükler). Yükleme yaklaşık 10–20 saniye sürer. Durum çubuğundaki **Ready**, dosyaların ve modelin doğrulandığı
   anlamına gelir; modelin doğru olduğu anlamına gelmez.
7. **Analysis → AX-01** bölümünde analizi İngilizce veya Türkçe yazın ve **Ask AX-01** düğmesine basın. Çalışacak işin
   tam Guard önizlemesini göreceksiniz; onaylamak için **Run analysis**, vazgeçmek için **Discard plan**.

Kurulumdan sonra indirdiğiniz paket klasörünü silebilirsiniz; AXIOM kendi kopyasını tutar.

### Sorun giderme

- **"AXIOM Studio açılamıyor" / doğrulanmamış geliştirici:** yukarıdaki 4. adıma bakın. Uygulama bilerek noter onaylı değildir.
- **Intel Mac veya Windows:** desteklenmez.
- **Yetersiz depolama veya bellek:** paketi kurmadan önce yaklaşık 10 GB boş alan açın. AX-01 "memory or system limit"
  iletisiyle durursa diğer uygulamaları kapatıp **Load AX-01**'i yeniden deneyin veya Manual/Rules modunda devam edin.
- **Model paketi tanınmıyor:** doğrudan `manifest.json`, `model`, `adapter` ve `runtime` içeren klasörü seçin. AXIOM
  doğrulama sorunu bildirirse ZIP'i yeniden indirip SHA-256 değerini `SHA256SUMS` ile karşılaştırın.
- **AX-01 yüklemeden hemen sonra "Stopped with an error" diyor:** çıkardığınız klasörde 3. adımdaki `xattr` komutunu
  çalıştırın, Settings'ten paketi kaldırıp yeniden kurun.
- **AX-01 "needs more detail" diyor veya istemediğiniz bir şey öneriyor:** bu bazen beklenir (model kartındaki
  sınırlamalara bakın). İsteği yeniden yazın, **Rules**'a geçin veya analizi **Manual** modda kurun. Okumadığınız planı
  asla çalıştırmayın.
- **Verilerim nerede?** Sonuçlar, Passport'lar ve model paketi yalnızca bu Mac'te,
  `~/Library/Application Support/dev.axiom-local.studio/` altında saklanır.
