# STUDIO-005 public datasets (used for the walkthrough only)

Both files were built outside the repository from official public downloads made on **2026-11-29**. **No raw or derived
third-party data is committed.** Values were copied, never computed or invented, by a short script (kept outside the
repository with the downloads). The application read them only through its own file panel; it has no network access.

## 1. `turkiye_macro_wdi_1990_2024.csv`

- **Source:** World Bank, World Development Indicators, API v2, country `TUR`, `date=1990:2024`
  (`https://api.worldbank.org/v2/country/TUR/indicator/<code>?format=json&per_page=200&date=1990:2024`), dataset last
  updated 2026-11-11 according to the API.
- **License:** Creative Commons Attribution 4.0 (World Bank open data terms).
- **Columns and units:** `year`; `gdp_growth_pct` (NY.GDP.MKTP.KD.ZG, GDP growth, annual %); `cpi_inflation_pct`
  (FP.CPI.TOTL.ZG, consumer prices, annual %); `unemployment_pct` (SL.UEM.TOTL.ZS, % of labour force, modelled ILO
  estimate); `exports_pct_gdp` (NE.EXP.GNFS.ZS); `gdp_per_capita_usd_2015` (NY.GDP.PCAP.KD, constant 2015 US$);
  `fdi_inflow_pct_gdp` (BX.KLT.DINV.WD.GD.ZS, net inflows, % of GDP).
- **Shape:** 35 rows (1990 to 2024), 7 columns, UTF-8 without BOM, comma delimiter, dot decimal mark.
- **Missing values:** 1 (`unemployment_pct` for 1990, empty in the source).
- **SHA-256:** `1ca7e779afbe5eded8063e5d8bb65648e83b4595231c4e60ac37df670c1e65e8`.

## 2. `turkiye_provinces_nuts3_2024.csv`

- **Source:** Eurostat dissemination API (SDMX 2.1, SDMX-CSV): `nama_10r_3gdp` (GDP at current market prices by NUTS 3
  region), `demo_r_pjanaggr3` (population on 1 January by NUTS 3 region), and the `ESTAT/GEO` code list for region names.
- **License:** Eurostat copyright notice: reuse is authorised provided the source is acknowledged (Commission Decision
  2011/833/EU).
- **Columns and units:** `province_code` (NUTS 3, TR100 to TRC34); `province` and `nuts1_region` (names from the code list,
  with Turkish letters); `nuts2_code`; `population_2024` (persons, 1 January 2024); `gdp_per_capita_eur_2015` and
  `gdp_per_capita_eur_2024` (EUR_HAB, euro per inhabitant, current prices); `gdp_per_capita_pps_2024`
  (PPS_EU27_2020_HAB); `gdp_per_capita_pps_index_eu27_2024` (PPS_HAB_EU27_2020, EU27 = 100); `gdp_mio_eur_2024` (million euro).
  2024 is the latest year with a value for all 81 provinces in every GDP unit used.
- **Shape:** 81 rows, 10 columns, UTF-8 without BOM, comma delimiter, dot decimal mark.
- **Missing values:** none. No observation in the selected cells carries an Eurostat flag.
- **SHA-256:** `a024ddd6f8ecaa02b7facbc17f0a94b92f2b0b84a6ed16d2a9768337a8071d77`.

## Raw downloads (SHA-256, outside the repository)

| File | SHA-256 |
|---|---|
| `wb_NY.GDP.MKTP.KD.ZG.json` | `bddb6c35c870335015d38e5ff4287cd45e5cdf95e448ace4ad984f296c87d07c` |
| `wb_FP.CPI.TOTL.ZG.json` | `b125ccf210d424025c7ad0151798e9170f5a8d74e6aa12d37acb75db9cc14331` |
| `wb_SL.UEM.TOTL.ZS.json` | `70b4ecc742edf8a433f21425b0cbdee30c59872094444de3c54ac788e8754ae5` |
| `wb_NE.EXP.GNFS.ZS.json` | `bc55fe4ba9d1b86090cc4ff4cf986a2a68800cab6d897d4f1d2697d0e99f40b8` |
| `wb_NY.GDP.PCAP.KD.json` | `c8cd534ea9644c364ef85f6a66482d5da2d3dce4b27c04a48aff78a02f366abf` |
| `wb_BX.KLT.DINV.WD.GD.ZS.json` | `c59585ecff630ae4c117ada3ec1ebb23cff7bdf9c38a4bda6cfbbf29ee90f0b7` |
| `es_nama_10r_3gdp.csv` | `f6aeeeb73e85a6d1d2dfb712fd977bfd5821ea52c66b9fd5289c74da9e9f92be` |
| `es_demo_r_pjanaggr3.csv` (`startPeriod=2022`) | `f412fea87f6c00783e387c5987976b7ebd3da86151786185e892f3d01510e17f` |
| `es_geo_codelist.tsv` | `ce564e71882e45d18a617111ebb87685720d958a4b21fab12bcb8473246291bd` |

Other files downloaded while looking for a regional labour-market table (`tgs00010`, `tgs00007`, and a `tgs00005` request
that the API answered with "not available for dissemination") were not used.

## Limits

These files were used to exercise the product, not to make economic claims. Nothing in STUDIO-005 states a finding about
the Turkish economy; the AX-01 requests made with them are recorded in [MODEL_REQUESTS.md](MODEL_REQUESTS.md) without any
accuracy claim.
