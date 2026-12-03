# LunarGround-Sim — Step 1: Data Provenance Table

**Document status:** Step 1 of 7 — for approval. No physics code has been written yet.
**Audit date:** 2026-11-25 (all URLs probed from the build environment, `curl -L` with a browser user-agent).
**Scope:** suited-astronaut ESD at a lunar South Pole lander (NASA Lunar Grounding Challenge).
**Disclaimer carried into every downstream artifact:** *Engineering model, not flight-certified.*

---

## 1. Purpose and rules this table enforces

Every physical number that enters the simulation must trace to a row in this table. The registry
(`parameters.yaml`, deliverable 3) will be generated *from* this table, and each entry must carry:

| Field | Meaning |
|---|---|
| `value` | numeric value in SI, as stored |
| `unit` | pint-parsable unit string |
| `uncertainty` | explicit interval or distribution (never a bare ± without basis) |
| `source` | author/agency, document ID, year, and the DOI or section/page where the number appears |
| `confidence` | `MEASURED` \| `DERIVED` \| `LITERATURE-ESTIMATE` \| `ASSUMPTION` |
| `access` | `OPEN` \| `REGISTRATION` \| `PAYWALL` \| `UNAVAILABLE` |
| `retrieved` | UTC timestamp of fetch |
| `sha256` | hash of the cached file |

**Hard rule:** if a number cannot be traced to a row here, it is an `ASSUMPTION`. Assumptions appear
in red in the report, are swept in global sensitivity analysis over a stated wide range, and are
listed in the report's ASSUMPTION section. There is no "typical value" path into the model.

### Access-status legend

- **OPEN** — fetched successfully unattended (HTTP 200), content is what we expect.
- **REGISTRATION** — exists and is public in principle, but requires an account/SSO and cannot be
  fetched by the pipeline unattended.
- **PAYWALL** — publisher or standards body requires a subscription; metadata/abstract is public.
- **BOT-BLOCKED** — the site returns 403 to automated clients but is human-accessible.
- **UNAVAILABLE** — probed and not reachable at the expected path; must be re-pinned.

---

## 2. Environment datasets (Module M1 — Environment)

| ID | Dataset | Provider / URL | What it provides | Module | Access (probe) |
|---|---|---|---|---|---|
| **ENV-01** | ARTEMIS (THEMIS P1/P2) Level-2, probe A (`tha/l2`) | NASA SPDF/CDAWeb — `https://cdaweb.gsfc.nasa.gov/pub/data/themis/tha/l2/` | Electron (ESA) and ion (ESA) density, temperature, 3-D flux distributions; FGM/EFI fields, in lunar orbit 2010→present. The only long-baseline *in-situ* lunar plasma dataset. | M1 (scenario library: solar wind, tail lobe, plasma sheet, wake) | **OPEN** (200) |
| **ENV-02** | ARTEMIS Level-2, probe B (`thb/l2`) | CDAWeb — `https://cdaweb.gsfc.nasa.gov/pub/data/themis/thb/l2/` | Same instrument suite, second spacecraft → separates spatial from temporal variation in the wake/tail crossing. | M1 | **OPEN** (200) |
| **ENV-03** | Wind SWE (solar wind experiment), `swe_h0` | CDAWeb — `https://cdaweb.gsfc.nasa.gov/pub/data/wind/swe/swe_h0/` | Upstream proton density, bulk speed, temperature. Upstream boundary condition for tail/wake scenarios. | M1 | **OPEN** (200) |
| **ENV-04** | Wind 3DP | CDAWeb — `https://cdaweb.gsfc.nasa.gov/pub/data/wind/3dp/` | Electron velocity distributions incl. suprathermal tail (the population that drives negative charging). | M1, M2 (non-Maxwellian electron flux) | **OPEN** (200) |
| **ENV-05** | OMNIWeb high-resolution | NASA SPDF — `https://spdf.gsfc.nasa.gov/pub/data/omni/high_res_omni/` | Propagated L1 solar wind (n, V, T, B), plus F10.7 and Kp. Used to *label* epochs: solar wind / magnetosheath / tail lobe / plasma sheet / SEP. | M1 (scenario classifier) | **OPEN** (200) |
| **ENV-06** | OMNIWeb low-resolution | NASA SPDF — `https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/` | 1 AU / 5 min context series, long-baseline statistics for scenario sampling. | M1 | **OPEN** (200) |
| **ENV-07** | Lunar Prospector MAG/ER — Electron Reflection derived bundle | NASA PDS4 — `urn:nasa:pds:lp-mager-derived` (`https://pds.nasa.gov/ds-view/pds/viewBundle.jsp?identifier=urn%3Anasa%3Apds%3Alp-mager-derived&version=1.0`); collection page at PDS/PPI `https://pds-ppi.igpp.ucla.edu/collection/LP-L-MAG-ER-3-RDR-ELECTRON-REFLECTION-V1.0` | Time-ordered effective electron reflection coefficients and derived quantities, 1998-06-08→1999-06-27. This is the substrate for the Halekas remote-sensing retrieval of **lunar surface potential**. | M2 (validation anchor), M1 (tail/shadow potential climatology) | **OPEN** (200) |
| **ENV-08** | Lunar Prospector mission/level-1 archive at PDS/PPI | `https://pds-ppi.igpp.ucla.edu/mission/Lunar-Prospector` | Level-1 MAG/ER time series (count rates by energy channel, field). Raw counts for re-deriving spectra if the derived product is insufficient. | M1, M2 validation | **OPEN** (200) |
| **ENV-09** | Chandrayaan-3 RAMBHA-LP (Langmuir probe), near-surface plasma | ISRO ISSDC **PRADAN** — `https://pradan.issdc.gov.in/ch3/` | First *in-situ* near-surface (≈2 m) electron density and temperature at the south polar landing site (69.36°S, 32.34°E), lunar day 2023-08-24→09-03, incl. dusk-terminator crossing. The single most relevant measured environment for this study. | M1 (south-pole ground truth), M2 validation | **REGISTRATION** — HTTP 403 to unattended fetch; PDS4-formatted data released publicly 2024-08-23 but distributed behind ISSDC SSO. **Blocking — see §7.** |
| **ENV-10** | Chandrayaan-2 CHACE-2 | ISSDC PRADAN — `https://pradan.issdc.gov.in/` (Chandrayaan-2 node) | Neutral/ion composition of the tenuous lunar exosphere; constrains the neutral background for gas-dependent breakdown (Paschen applicability) and surface-bound exosphere density. | M1 (only where gas exists), M5 (Paschen validity gate) | **REGISTRATION** — as ENV-09. **Blocking.** |
| **ENV-11** | LRO SPICE kernels (CK/SPK/IK/FK/LSK/PCK) | NAIF — `https://naif.jpl.nasa.gov/pub/naif/pds/data/lro-l-spice-6-v1.0/` | Ephemerides and attitude → **solar elevation angle at any south-pole site and epoch**, Earth/Moon geometry, shadow/PSR illumination state. Drives photoemission and terminator scenarios. | M1 (illumination driver), M3 (photoemission angle) | **OPEN** (200) |
| **ENV-12** | LOLA / SLDEM2015 topography | PDS (LOLA node; `https://imbrium.mit.edu/` verified) — exact product path to be pinned at fetch time | Terrain/height fields for horizon and shadowing computation at the lander site; slope for suit-regolith contact geometry. | M1 (PSR/shadow masks), M4 (contact geometry) | **OPEN** (site 200; product path to pin) |

### Values already extracted from ENV-07/08 lineage (Halekas 2008, Table 1) — to be registry entries

These are the *measured* region-by-region numbers the environment module must be able to reproduce:

| Region | Electron density (cm⁻³) | Electron temperature | Lunar surface potential |
|---|---|---|---|
| Tail lobe | 0.001 – 0.5 | < 100 eV | −150 to 0 V |
| Plasma sheet | 0.01 – 1 | 100 eV – 2 keV | −1000 to 0 V |
| Solar wind | 0.5 – 10 | 5 – 30 eV | < +20 V |
| Wake | 0.001 – 0.1 | 50 – 150 eV | −200 to 0 V |
| SEP event (wake) | 0.001 – 0.1 | 50 eV – 1 keV | −1000 to −4000 V |

Cross-check available: Halekas et al. 2009 reports nightside potentials up to **−4.5 kV** during large
solar proton events (a hard upper bound for the SEP scenario), and Farrell et al. 2007/2008 report
dayside surfaces at **+1 to +5 V** with a photoelectron density of **~100 cm⁻³**.

---

## 3. Charging theory, measurements and mission documents (Modules M2, M3, M5, M7)

| ID | Document | URL | What it provides | Module | Access |
|---|---|---|---|---|---|
| **THY-01** | NASA-HDBK-4002B, *Mitigating In-Space Charging Effects — A Guideline* (2022-06-07, 181 pp.) | `https://standards.nasa.gov/sites/default/files/standards/NASA/B/0/2022-06-07-NASA-HDBK-4002B-Approved.pdf` | Canonical surface-charging framework: current balance, photoemission and secondary-emission yield models, dielectric charging and breakdown, ESD-mitigation design rules, worked surface-potential equations. Primary source for M2's current terms and M7's pass/fail philosophy. | M2, M3, M7 | **OPEN** (200, 4.5 MB) |
| **THY-02** | NASA-STD-4005A w/Change 1, *LEO Spacecraft Charging Design Standard* | `https://standards.nasa.gov/standard/NASA/NASA-STD-4005` (PDF under `.../A/0/Historical/nasa-std-4005.pdf`) | Requirements-level thresholds and verification practice for plasma interaction/arcing. Supplies the *requirement structure* the hazard module reports against. | M7 | **OPEN** (200) |
| **THY-03** | NASA-STD-6001B w/Change 3, *Flammability, Offgassing, and Compatibility* (2025-06-09) | `https://standards.nasa.gov/sites/default/files/standards/NASA/B-w/CHANGE-3/3/2025_06_25_NASA-STD-6001B_w_Change_3_FINAL_Admin-Change-FINAL.pdf` | NASA's O₂-compatibility test methods and acceptance criteria — the framework in which any "ignition energy" threshold must be stated for a suit/lander O₂ atmosphere. | M7 (O₂ ignition criterion) | **OPEN** (200, 2.2 MB) |
| **THY-04** | Halekas, Delory, Lin, Stubbs, Farrell, *Lunar Prospector observations of the electrostatic potential of the lunar surface and its response to incident currents*, JGR 113, A09102 (2008), doi:10.1029/2008JA013194 | `https://agupubs.onlinelibrary.wiley.com/doi/10.1029/2008JA013194` | **Primary validation target #2.** Measured nightside surface potentials and the region table reproduced in §2; also the spacecraft-potential correction method we must mirror when comparing our model to their retrieval. | M2 validation | **BOT-BLOCKED** (403 to curl); abstract/table accessible to humans. Full text may be paywalled. |
| **THY-05** | Halekas et al., *Lunar surface charging during solar energetic particle events*, JGR 114, A07103 (2009), doi:10.1029/2009JA014113 | `https://agupubs.onlinelibrary.wiley.com/doi/full/10.1029/2009JA014113` | SEP-event potentials to −4.5 kV; the finding that thermal+suprathermal+energetic fluxes with secondary emission reproduce 8 of 11 events. Defines the SEP scenario bound **and** its known model failure modes (must appear in limitations). | M1, M2, M7 | **BOT-BLOCKED**; abstract public. |
| **THY-06** | Farrell, Stubbs, Delory, Vondrak, Collier, Halekas, Lin, *Concerning the dissipation of electrically charged objects in the shadowed lunar polar regions*, GRL 35, L19104 (2008) | `http://sprg.ssl.berkeley.edu/adminstuff/webpubs/2008_grl_L19104.pdf` | **Dissipation timescales**: ~1 ms in weakly sunlit terminator/daylight, up to 100s of seconds in current-starved shadow. Directly gives M2's leakage term and M7's "time-to-safe-voltage" reference behaviour. | M2 (leakage), M7, all mitigation comparisons | **OPEN** (200, free author copy) |
| **THY-07** | Jackson, Farrell, Killen, Delory, Halekas, Stubbs, *The Discharging of Roving Objects in the Lunar Polar Regions*, NASA/GSFC (2012), NTRS 20120012578 | `https://ntrs.nasa.gov/api/citations/20120012578/downloads/20120012578.pdf` | **The closest published analogue to this project**: an equivalent-circuit model of a *stepping astronaut*, with per-step tribo-charge, boot-sole vs whole-suit capacitance, crater-location-dependent collection currents, and perpetual charging at 2 s cadence reaching < −2 kV in ~30 s. Supplies the M2/M3 model skeleton and a **validation target #5**. | M2, M3, M4, M5 | **OPEN** (200, 2.4 MB) |
| **THY-08** | Farrell, Stubbs, Halekas, Killen, Delory, Collier, Vondrak, *Anticipated electrical environment within permanently shadowed lunar craters*, JGR 115, E03004 (2010), doi:10.1029/2010JE003464 | DOI resolves via AGU (blocked to curl); also cited as ref. [4] of THY-07 | Crater plasma-expansion model: leeward-wall potentials and **surface ion currents of 10–40 nA/m² (topside) falling to 0.04 nA/m² (leeward wall)** — the numbers that make PSR charging "current-starved". | M1 (PSR/wake scenarios), M2 | **BOT-BLOCKED**; values recovered from THY-07. |
| **THY-09** | Farrell et al., *Complex electric fields near the lunar terminator: the near-surface wake and accelerated dust*, GRL 34, L14201 (2007), doi:10.1029/2007GL029312 | `https://agupubs.onlinelibrary.wiley.com/doi/full/10.1029/2007GL029312` | Terminator/wake potential relations (φ = +kT_p/e·ln(J_p/J_e) dayside; φ = −kT_e/e·ln(J_e/J_i) nightside) and the Debye-scale field that dust sees. | M2 (analytic limit checks) | **BOT-BLOCKED**; relations recoverable from THY-06/THY-07 text. |
| **THY-10** | Zhou et al., *Theoretical analysis of the electric potential and the electrostatic dust transport around the Shackleton crater* (2023), doi:10.1007/s11430-022-1143-3 | `https://www.sciengine.com/doi/10.1007/s11430-022-1143-3` | Open-access South-Pole-specific crater model: floor charges negative, **−175 V on the leeward wall**, dust emitted to ~10 km. Gives an independent, site-specific PSR bound. | M1 (Shackleton scenario), M7 | **OPEN** (open access) |
| **THY-11** | NASA/TP-20220018746, *Lunar Dust Mitigation: A Guide and Reference* (2023) | `https://ntrs.nasa.gov/api/citations/20220018746/downloads/TP-20220018746.pdf` | Monolithic, citable review tying together photoemission charging, tribo-charging, work functions, dust adhesion and mitigation-trade data; used here as the **bibliographic spine** for values whose primary papers are paywalled (each value still cited to its primary source). | M2, M3, M7 + all mitigations | **OPEN** (200, 25 MB) |
| **THY-12** | Popel, Golub', Zelenyi, *Photoelectron distribution function over the illuminated part of the Moon*, EPJD 68:245 (2014) | `https://link.springer.com/content/pdf/10.1140/epjd/e2014-50214-4.pdf` | Quantitative statement that the regolith quantum yield is the dominant uncertainty in near-surface photoelectron density; work function range **5–6 eV**. Grounds the photoemission ASSUMPTION flag. | M3, M2 | Abstract open; PDF may be paywalled. |

---

## 4. Regolith, simulant and dielectric properties (Modules M2, M3, M4)

| ID | Source | URL | Provides | Module | Access |
|---|---|---|---|---|---|
| **REG-01** | *Lunar Regolith Simulant User's Guide*, Rev. A, NASA/TM-20240011783 (2024-10-28) | `https://ntrs.nasa.gov/api/citations/20240011783/downloads/Lunar_Regolith_Simulant_Users_Guide_Rev_A_28OCT.pdf` | Authoritative, NASA-blessed property compilation for LHS-1/LMS-1 and 13 other simulants: mineralogy, PSD, bulk density, geotechnical figures of merit, with stated provenance per value. Primary registry source for simulant properties. | M3 (dust loading), M4 (contact geometry) | **OPEN** (200, 5.8 MB) |
| **REG-02** | Exolith / Space Resource Technologies — LHS-1 spec sheet (batch-versioned) | `https://spaceresourcetech.com/products/lhs-1-lunar-highlands-simulant` | Manufacturer's per-batch mineralogy, density, PSD. Batch-specific: the registry must pin a **batch code and spec-sheet revision date**, not "LHS-1". | M3, M4 | **OPEN** (200) |
| **REG-03** | Exolith — LMS-1 spec sheet (batch-versioned) | `https://spaceresourcetech.com/products/lms-1-lunar-mare-simulant` | As REG-02, mare simulant (low-Ti basalt end of the charging range). | M3, M4 | **OPEN** (200) |
| **REG-04** | *Dielectric Properties of Lunar Simulant Materials*, NASA NTRS 20250009115 | `https://ntrs.nasa.gov/api/citations/20250009115/downloads/Dielectric%20Prop%20of%20Lunar%20Simulant%20Material.pdf` | ε′ and ε″ vs temperature (−196→1000 °C) at six frequencies for 17 simulants, cavity-perturbation method, density-normalized to 1.75 g/cm³. The defensible basis for regolith permittivity in the M4 capacitance model. | M4, M5 | **OPEN** (API path) |
| **REG-05** | Olhoeft/Gold Apollo dielectric model as applied to LHS-1/LMS-1 (EPSC2022-243; Mini-RF PSR inversion, ISPRS 2023) | `https://presentations.copernicus.org/EPSC2022/EPSC2022-243_presentation-h961371.pdf` ; `https://www.sciencedirect.com/science/article/pii/S092427162300014X` | ε′ ≈ **6.4** for compacted LHS-1/LMS-1 at their measurement band; PSR fines ε′ ≈ **3.01** vs 3.43 (mare) / 4.13 (highlands) from Mini-RF. Gives the *loose PSR* end of the permittivity range — the case that matters here. | M4 | EPSC **OPEN**; ISPRS **PAYWALL** |
| **REG-06** | Carrier, Olhoeft & Mendell, "Physical Properties of the Lunar Surface", in *Lunar Sourcebook* (1991), Ch. 9 | LPI: `https://www.lpi.usra.edu/publications/books/lunar_sourcebook/` (bot-blocked 403 to curl) | The classic measured regolith electrical conductivity vs temperature: **~10⁻⁶ S/m at 1000 K → as low as ~10⁻¹⁷ S/m at 100 K**, plus permittivity/loss-tangent tables. This is the single most important number for PSR leakage — and the reason shadowed charge does not bleed away. | M2 (leakage R), M4 | **BOT-BLOCKED**; values as adopted by THY-07 ref. [9]. Free PDF from LPI to humans. |

> **Note on REG-06:** the conductivity range spans 11 decades over the polar temperature range. It will
> enter the registry as a temperature-dependent *function with stated uncertainty*, not a scalar, and the
> sensitivity analysis must report its rank explicitly.

---

## 5. Photoemission, triboelectric charging and dust (Modules M3, M4)

| ID | Source | URL | Provides | Module | Access |
|---|---|---|---|---|---|
| **TRI-01** | *Milestones for Experimental Determination of Optical Properties…* (photoelectric efficiencies/yields of individual Apollo 17, Luna 24 and JSC-1 grains), NTRS 20070014798 | `https://ntrs.nasa.gov/api/citations/20070014798/downloads/20070014798.pdf` | Grain-size-resolved photoelectric yield for real returned lunar material and simulant — the only class of measurement that constrains M3's emission term from *lunar* material. | M3, M2 | **OPEN** (200, 2.1 MB) |
| **TRI-02** | *The Use of Tribocharging in the Electrostatic Beneficiation of Lunar Simulant*, NTRS 20130011155 / 20130011637 | `https://ntrs.nasa.gov/api/citations/20130011155/downloads/20130011155.pdf` | **Measured charge-to-mass (Q/M) of lunar simulant vs Al, Cu, stainless steel and PTFE**, with work functions (Al 4.28, Cu 4.65, SS 5.04, PTFE 5.75 eV) and derived regolith work function **≈5.4 eV** (MLS-1) vs **5.8 eV** (JSC-1, Sternovsky). Direct input for M3's per-material-pair charge model. | M3 | **OPEN** (200) |
| **TRI-03** | Forward, Lacks, Sankaran, *Triboelectric charging of lunar regolith simulant*, JGR 114, A10109 (2009) | `https://agupubs.onlinelibrary.wiley.com/doi/10.1029/2009JA014559` | JSC-1 grain–grain charging: small grains charge negative, large positive (size-segregated charging). Brackets the sign convention and magnitude for M3. | M3 | **BOT-BLOCKED**; abstract public. |
| **TRI-04** | *Adhesion in a Vacuum Environment and its Implications for Dust Mitigation…*, NASA/TM-2012-217723, NTRS 20120014578 | `https://ntrs.nasa.gov/api/citations/20120014578/downloads/20120014578.pdf` | UHV-measured **triboelectric affinity (nC/J)** of suit-relevant polymers: PTFE/FEP −190, Mylar −40, polycarbonate −5, soda-lime glass +25, with sputter-cleaned vs as-received columns. The empirical bridge from "material pair" to "charge per contact energy" — i.e. the calibration for M3's charge-per-step. | M3, M4 (adhesion force → dust layer) | **OPEN** |
| **TRI-05** | *Adhesion of lunar simulant dust to materials under simulated lunar environment conditions* (Acta Astronautica, 2022) | `https://www.sciencedirect.com/science/article/abs/pii/S009457652200340X` | Dust shedding under vacuum ± UV for **Orthofabric**, Z93P, Al, anodized Al. Ortho fabric is the actual outer layer of the EMU — the only entry in this table that measures the *real suit material*. | M3, M4, mitigations | **PAYWALL** (abstract public) |
| **TRI-06** | Champlain et al., *Lunar dust simulant charging and transport under UV irradiation in vacuum*, JGR 2016, doi:10.1002/2015JA021738 | `https://agupubs.onlinelibrary.wiley.com/doi/10.1002/2015JA021738` | Bench-scale photoemission current densities under VUV (incl. the 0.45 nA/cm² baseline vs 140 nA/cm² forced case) and secondary-emission treatment. Sanity bound for the photoemission term. | M2, M3 | **BOT-BLOCKED**; abstract public. |
| **TRI-07** | *Electrostatic charging of the lunar surface* (ICES 2022), NTRS 20220007230 | `https://ntrs.nasa.gov/api/citations/20220007230/downloads/FinalManuscript-Electrostatic%20charging%20of%20the%20lunar%20surface-ICES%202022.pdf` | Instrumented triboelectric sensor flown/qualified for lunar surface charging (sensitivity 1.8 kV/V, range 7.3 kV, resolution 3.5 V, charge range 1800 pC). Useful both as a *measurement uncertainty* template and as a candidate mitigation-verification instrument. | M3, M7 | **OPEN** |

---

## 6. Suit geometry, capacitance and hazard thresholds (Modules M4, M5, M7)

| ID | Source | URL | Provides | Module | Access |
|---|---|---|---|---|---|
| **CAP-01** | THY-07 (Jackson et al. 2012) astronaut equivalent circuit | see THY-07 | Published, peer-reviewed capacitance assumptions for a suited astronaut: **conducting suit C ≈ 100 pF, plasma-collecting area A ≈ 1.2 m², body radius ≈ 1 m; boot sole C ≈ 10 pF, r = 0.1 m, A ≈ 0.12 m²**; per-step charge ≈ 10⁻⁸ C (conducting) / 10⁻¹⁰ C (insulating) → **136 V / 14 V** impulse per step. This is the *only* published capacitance pair set we have found; it will be treated as `LITERATURE-ESTIMATE` and cross-checked against our own sphere/ellipsoid+FEM computation. | M4, M2 | **OPEN** |
| **CAP-02** | Greason, *Quasi-static analysis of ESD and the human body using a capacitance model*, J. Electrostatics 35(4) (1995) | `https://sciencedirect.com/science/article/pii/0304388695000267` | Validated **multi-sphere human capacitance model** (the method we will adapt to an ellipsoid-approximated suit) plus capacitance-vs-posture/floor-gap data. | M4 | **PAYWALL** |
| **CAP-03** | *Modelling the electrostatic potential and capacitances of a human walking* (J. Electrostatics, 2025) | `https://www.sciencedirect.com/science/article/pii/S0304388625001676` | State-of-the-art articulated-body walking capacitance: C to ground varies with limb pose and sole thickness; confirms 100–150 pF is a *model* value, not a measured constant. Grounds the ±range on CAP-01. | M4, M3 (walking cadence) | **PAYWALL**; abstract gives the 100–150 pF / 1.5 kΩ statement. |
| **CAP-04** | ANSI/ESDA/JEDEC JS-001 (HBM) + ESDA *Fundamentals of ESD, Part 5* | `https://www.esda.org/assets/Documents/Fundamentals-of-ESD-Part-5-Device-Sensitivity-and-Testing.pdf` | **Human-body model: 100 pF in series with 1.5 kΩ**, derived historically from mine-gas explosion testing. Public, authoritative, citable. | M5 (reference discharge waveform), M7 (human-shock criterion) | **OPEN** (200); the JS-001 standard itself is **PAYWALL**. |
| **CAP-05** | ANSI/ESD S20.20 (program requirements) | `https://www.esda.org/downloadfile/1559-71526492a8e8a814e22d1821b02ad720020545a0/` | Control-program thresholds: HBM-sensitive below 100 V, CDM below 200 V; isolated-conductor handling rules. Defines "safe" for electronics in a way a reviewer will accept. | M7 | **OPEN** (200) |
| **CAP-06** | IEC 61340-3-1/-3-2 (HBM/MM test methods) | `https://www.iso.org/standard/62268.html` | International counterpart to CAP-04; needed if the report must be IEC-referenced. | M7 | **PAYWALL** (ISO/IEC store) |
| **CAP-07** | ASTM G63 (*O₂ systems, materials selection*) and G94 (*ignition sensitivity / MIE in O₂*) | `https://www.astm.org/g0063-15r23.html`, `https://www.astm.org/g0094-23.html` | The **minimum-ignition-energy test methodology and reporting basis** in oxygen-enriched atmospheres — the threshold the hazard module compares discharge energy against. | M7 (O₂ ignition pass/fail) | **PAYWALL** (403) — see §7. |
| **CAP-08** | NASA-STD-3001 (human factors, body dimensions) | `https://standards.nasa.gov/standard/NASA/NASA-STD-3001` (path returned 404; volume-specific PDFs to pin) | Anthropometric envelope for the ellipsoid suit model in the absence of an AxEMU-specific geometry release. | M4 (geometry input) | **UNAVAILABLE at probed path**; must be re-pinned. |

### Suit geometry caveat (explicit)

No public, citable **AxEMU/xEMU capacitance measurement** exists in the sources we audited. NASA has
published suit mass and mobility figures, not capacitance. Therefore:

- Suit **dimensions** → `DERIVED` from NASA-STD-3001 anthropometry + published suit mobility ranges.
- Suit **capacitance** → computed by us (sphere/ellipsoid analytic + FEM cross-check), reported as a
  distribution, and calibrated against CAP-01's 100 pF / 10 pF pair. Marked `DERIVED` with the
  discrepancy vs CAP-01 shown in the validation section.
- Any parameter that only a suit vendor could supply (layer thicknesses, surface resistivity of the
  outer Orthofabric laminate) → `ASSUMPTION`, red-flagged, swept.

---

## 7. Sources that could not be accessed — decisions required before proceeding

Per your rule, these are escalated rather than substituted.

| ID | Problem | Why it matters | Proposed fallback (needs your approval) |
|---|---|---|---|
| **ENV-09 / ENV-10** | PRADAN returns **HTTP 403** to unattended fetch; data release requires ISSDC SSO registration, and CHACE-2 may require an approved proposal. | RAMBHA-LP is the only *in-situ* south-pole near-surface measurement. Losing it weakens the south-pole anchor of M1 and one validation case. | (a) You register/fetch the RAMBHA-LP Level-2 products and drop them into `data/raw/chandrayaan3/`; or (b) I use the **published** values (N_e = 380–600 cm⁻³, T_e = 3000–8000 K, MNRAS 2025 / ISRO release) as `LITERATURE-ESTIMATE` with the paper as source, and mark the raw-data ingestion path `UNAVAILABLE` in the provenance table and report. Option (b) does not invent data, but the report will say the raw archive was not ingested. |
| **CAP-07** | ASTM G63/G94 are paywalled (403). | Without them, the O₂ ignition threshold is not citable to its primary standard, and M7's Pass/Fail loses its strongest leg. | (a) You supply PDFs (institutional access); or (b) I implement the threshold as an **ASSUMPTION range** derived from NASA-STD-6001B test methods + publicly summarized MIE values, red-flagged, and the report states the primary standard was not read. |
| **CAP-06** | IEC 61340 series paywalled. | Only needed if you want IEC-referenced thresholds rather than ESDA. | Default to ESDA (CAP-04/05, both public) and note IEC as unread. |
| **THY-04, 05, 08, 09; TRI-03, 06; REG-05 (ISPRS); CAP-02, 03; TRI-05** | Publisher sites 403 to automated clients / paywalled full text. | We need *specific numbers*, not the narrative. | Use the abstract + the free NTRS/free-copy restatements (THY-07, THY-11 carry most of these values with citation). Each such value is tagged `LITERATURE-ESTIMATE` and the report's provenance table records "primary full text not read; value taken from <secondary>, which cites <primary>". **Flag if you want this handled differently.** |
| **CAP-08** | NASA-STD-3001 path 404. | Anthropometric basis for suit geometry. | Re-pin the volume PDFs at build time; if they can't be pinned, geometry becomes a pure `ASSUMPTION` with a wide sweep. |

---

### 7.1 Resolutions (approved 2026-11-25)

| ID | Decision | Effect on the model |
|---|---|---|
| ENV-09 / ENV-10 | **Published values as `LITERATURE-ESTIMATE`; raw archive flagged as not ingested.** | South-pole density/temperature enter from the peer-reviewed RAMBHA-LP results (N_e = 380–600 cm⁻³, T_e = 3000–8000 K, MNRAS 2025 / ISRO release). Every report states that the PRADAN Level-2 files were never downloaded. `pradan.py` will accept a manual drop if you later provide the files; nothing is fabricated in the meantime. |
| CAP-07 (ASTM G63/G94) | **ASSUMPTION, red-flagged and swept.** | The O₂ ignition threshold is implemented as a wide assumption range bracketed by NASA-STD-6001B test methodology plus public ESDA/MIE summaries, with an explicit note that the primary ASTM standard was not read. It appears in the assumption ledger and in the sensitivity ranking. |
| CAP-06 (IEC 61340) | **Deferred; ESDA (CAP-04/05) is the reference.** | Thresholds are ESDA-referenced (public, citable). IEC is listed as unread in the limitations block. |
| BOT-BLOCKED journal full texts | **Primary value via secondary carrier, honestly labelled.** | Values are tagged `LITERATURE-ESTIMATE`; the citation string records both the primary paper and the free source (THY-07 / THY-11) that restates the value. The report's provenance table says "primary full text not read". |
| CAP-08 (NASA-STD-3001) | **Re-pin at build time; otherwise pure `ASSUMPTION`.** | Suit geometry is either anthropometrically sourced or swept over a wide range and red-flagged. |

## 8. Module ↔ dataset cross-reference (the contract for steps 2–4)

| Module | Primary data | Theory / calibration | Validation target |
|---|---|---|---|
| **M1 Environment** | ENV-01…ENV-12 | THY-05, 08, 10 | Reproduce Halekas 2008 region table (§2) |
| **M2 Charging ODE** | ENV-07/08 (potentials), ENV-09 | THY-01, 06, 07, 09; REG-06 (leakage) | **Lunar Prospector measured potentials**; Jackson 2012 stepping-astronaut curves |
| **M3 Triboelectric** | TRI-02, TRI-04 | THY-07 (per-step formalism), TRI-03 | Per-step ΔV ≈ 136 V (conducting) / 14 V (insulating) |
| **M4 Capacitance** | CAP-01, CAP-02, REG-04/05 | THY-01 §appendix | Agreement with 100 pF suit / 10 pF boot within stated band |
| **M5 Discharge** | CAP-04, CAP-05 | THY-01, Fowler–Nordheim, Paschen | **Textbook RC** (analytic), **published Paschen curves**, **ISS EMU / plasma-contactor charging levels** |
| **M7 Hazard** | CAP-05, CAP-07, THY-03 | THY-01, THY-02 | Margin arithmetic against cited thresholds |
| **Mitigations** | TRI-04/05 (dust), THY-11 (trade data) | THY-01 design rules | Time-to-safe-voltage vs THY-06 dissipation baseline |

---

## 9. Provenance protocol (how steps 2–7 will honour this table)

1. **No network at analysis time.** All fetches go through `lunarground/fetch/`, which writes to
   `data/raw/<source-id>/` plus a sidecar `manifest.json` holding URL, UTC retrieval time, byte size,
   `sha256`, HTTP status and the source ID from this table.
2. **Immutable cache.** Analyses read only the cache; a missing cache entry is a hard error, never a
   silent re-download (reproducibility).
3. **One row per number.** `parameters.yaml` entries carry `source_id` referencing this table; the
   report generator renders the provenance table directly from the registry, so a value without a
   source cannot be printed.
4. **Reproducibility block** in every report: git commit hash, RNG seeds, package versions
   (`pip freeze`), cache manifest hashes, and the audit date of this table.
5. **Assumption ledger.** Every `ASSUMPTION` entry is emitted twice: red in the parameter tables and
   aggregated in the report's ASSUMPTION section, with the sensitivity rank that says how much each
   one actually matters.

---

## 10. Counts

- **Datasets/archives:** 12 environment + 6 regolith/property = **18**
- **Documents:** 12 theory/standards + 7 tribo/photoemission + 8 capacitance/hazard = **27**
- **Access status:** OPEN 24 · REGISTRATION 2 · PAYWALL 4 · BOT-BLOCKED 9 (with free restatements) ·
  UNAVAILABLE 2
- **Blocking for approval:** 2 (ENV-09/10 PRADAN, CAP-07 ASTM)

*Engineering model, not flight-certified.*
