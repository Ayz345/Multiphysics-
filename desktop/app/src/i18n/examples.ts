/**
 * A shipped example's title and first question in the window's language:
 * `exampleText(example, locale)`. The service's titles are English; the app's
 * own Turkish table (keyed by the example's file name) comes first in a Turkish
 * window, and the service's own text is the fallback everywhere. Proper names
 * (KRUSTY, Godiva, OpenMC, CalculiX, CALPHAD, Cantera, OpenFOAM) stay as they are.
 * A question is given only where the service has one (`first_ask`): none is made up.
 *
 *   exampleText({ file: "17_pressure_vessel.json", title, first_ask }, "tr")
 *     -> { title: "Basınçlı kap, kırk yıl", ask: "Ömrünün sonunda çatlak ne kadar büyür?",
 *          words: [every title and question in both languages, for a search] }
 */
import type { Locale } from "../api/types";

type Words = [title: string, ask?: string];

const tr: Record<string, Words> = {
  "01_msr.json": ["Yük takibinde erimiş tuz reaktörü", "Güç ne kadar salınır?"],
  "02_fusion.json": ["Füzyon diverteri ve üretim örtüsü", "Zırhın ön yüzü ne kadar ısınır?"],
  "03_repository.json": ["Jeolojik depo, 100 000 yıl", "Kap ne kadar ısınır, ne zaman?"],
  "04_proton_therapy.json": ["Proton tedavisi, 30 x 2 Gy", "Tümör hücrelerinin kaçı hayatta kalır?"],
  "05_dry_cask.json": ["Kullanılmış yakıt kuru depolama, yüz yıl", "Zarf ne kadar ısınır, en kötüsü ne zaman?"],
  "06_battery_runaway.json": ["Batarya paketinde ısıl kaçak, 3 mm bariyer", "Zorlanan hücre kaçağa girer mi?"],
  "07_solid_state.json": ["Katı hâl hücresi, 20 A/m2", "Lityum anoda ne hızla kaplanır?"],
  "08_electrolyzer.json": ["PEM elektrolizörü, on yıl", "Yığın ne kadar sıcak çalışır?"],
  "09_wind_farm.json": ["Rüzgâr çiftliği, 4 çap arayla", "Her makine ne kadar üretir?"],
  "10_gas_turbine.json": ["Gaz türbininin sıcak bölümü, 1750 K", "Kanat sürünme ömrünün ne kadarını harcar?"],
  "11_heart.json": ["Kalpte iletim, 2 uM engelleyici", "Dalga uzak uca ulaşır mı?"],
  "12_implant.json": ["Kalça protezi, on beş yıl", "Gövde ne kadar yorulur?"],
  "13_bioreactor.json": ["Beslemeli kesikli biyoreaktör", "Ne kadar biyokütle, ne zaman?"],
  "14_lpbf.json": ["Lazerle toz yatağında ergitme, 90 W", "İz erir mi?"],
  "15_chip.json": ["İleri teknoloji yonga, beş yıl", "Yonga ne kadar sıcak çalışır?"],
  "16_quantum.json": ["Kuantum işlemciye çarpan kozmik ışın", "Tek bir çarpma kaç kuaziparçacık üretir?"],
  "17_pressure_vessel.json": ["Basınçlı kap, kırk yıl", "Ömrünün sonunda çatlak ne kadar büyür?"],
  "18_hypersonic.json": ["Atmosfere dönüş ısı kalkanı", "Yüzey ne kadar ısınır?"],
  "19_satellite.json": ["Uydu, sekiz yıllık görev", "Görevin sonunda elektronik ne kadar bozulur?"],
  "20_ev_crash.json": ["Elektrikli araç, çarpmadan yangına", "Ezilen modül kaçağa girer mi?"],
  "21_lifetime_farm.json": ["Rüzgâr çiftliği: kanatlar ne kadar dayanır", "Her kanat kökü ne kadar yorulur?"],
  "22_map_wind.json": ["Rüzgâr çiftliği: rüzgâr aralığı boyunca yorulma", "Her kanat kökü ne kadar yorulur?"],
  "23_sensitivity_farm.json": ["Rüzgâr çiftliği: cevabı ne oynatır", "Her kanat kökü ne kadar yorulur?"],
  "24_uncertainty_farm.json": ["Rüzgâr çiftliği: ömür ne kadar kesin", "Her kanat kökü ne kadar yorulur?"],
  "25_bound_farm.json": ["Rüzgâr çiftliği: en kötü köşe", "Her kanat kökü ne kadar yorulur?"],
  "26_optimise_farm.json": ["Rüzgâr çiftliği: işe yarayan en hafif yük", "Her kanat kökü ne kadar yorulur?"],
  "27_converge_plate.json": ["Soğutulan levha: fiziğin cevabı mı, ağın cevabı mı", "Yalıtılmış yüz ne kadar ısınır, bunun ne kadarı ağdan gelir?"],
  "28_coupled_pin.json": ["Yakıt çubuğu: Monte Carlo ısıtma ve sonlu eleman sıcaklığı, iki yönlü", "Isıtma ve sıcaklık birlikte çözülünce yakıtın ortalama sıcaklığı nedir?"],
  "bracket_study.json": ["STEP dosyasından bir bağlantı parçası, iki adlı yüzünden tutulmuş"],
  "calculix_study.json": ["CalculiX esnek ısıl küp doğrulaması"],
  "calphad_study.json": ["CALPHAD Al-Zn erime oranı doğrulaması"],
  "cantera_study.json": ["Cantera analitik gaz reaktörü örneği"],
  "cht_study.json": ["Akış içinde ısıtılan levha: eşlenik ısı geçişi (iki OpenFOAM katılımcısı, preCICE)"],
  "couette_study.json": ["Couette akışı ve tam çözümü (OpenFOAM)"],
  "coupled_study.json": ["Sıcaklığa karşı güç, döngü olarak çözülmüş"],
  "decay_study.json": ["On yılda sezyum-137 bozunumu (OpenMC)"],
  "fuelrod_study.json": ["Yakıt çubuğu: pelet, boşluk ve zarf"],
  "godiva_study.json": ["Godiva kritiklik karşılaştırması (OpenMC)"],
  "gradient_study.json": ["Eksenel güç dağılımı ve yarattığı sıcak nokta"],
  "krusty_free_run_study.json": ["KRUSTY'nin tek saatte 15 sentlik serbest koşusu: nokta kinetiği, OpenMC kinetiği ve biçimi, kesik yakıtta geçici ısı, CalculiX genleşmesi (aşama 8, M3-7)"],
  "krusty_study.json": ["KRUSTY soğuk kritik, plaka kapalı (OpenMC, uygulamanın geometrisi)"],
  "meshfem_converge_study.json": ["Peletin en yüksek sıcaklığı, ağ inceltilerek", "peletteki en yüksek sıcaklık ve yeri"],
  "meshfem_fem_study.json": ["3B ağlanıp uygulamanın içinde çözülen pelet"],
  "meshfem_study.json": ["3B ağlanıp CalculiX ile çözülen pelet"],
  "natural_loop_study.json": ["Bir kolu sıcak olduğu için dolaşan döngü (FMI)"],
  "openmc_study.json": ["OpenMC su küresi taşınım doğrulaması"],
  "pellet_study.json": ["Silindir olarak çözülen, gücün olduğu yerden ısınan pelet"],
  "pincell_burn_study.json": ["Yakıt hücresinde tükenme, 250 W'ta beş gün (OpenMC)"],
  "pincell_study.json": ["LEU yakıt hücresinin özdeğeri ve Doppler katsayısı (OpenMC)"],
  "slab_too_hot_study.json": ["Rampayla ısıtılan levha: açık yüzü ne kadar süre fazla sıcaktı", "açık yüzdeki en sıcak yer, x+"],
  "tube_bank_study.json": ["Bir kez tarif edilip bir kuralla yerleştirilen dokuz borulu demet"],
  "tube_part_study.json": ["STEP dosyasından içi boş silindir, kapalı çözümüne karşı"],
  "tube_study.json": ["Basınçlı borudaki bir von Mises alanının üç sayısı", "borunun herhangi bir yerindeki en büyük von Mises gerilmesi"],
  "wall_placed_study.json": ["İki CAD dosyasından iki katmanlı duvar, biri döndürülüp yerleştirilmiş"],
  "wall_study.json": ["Tek CAD dosyasından iki katmanlı duvar"],
};

export interface ExampleRef {
  file?: string | null;
  path?: string | null;
  title: string;
  first_ask?: string | null;
}

/** an example's title and first question in `locale`, and every wording of them (both languages) for a search */
export function exampleText(x: ExampleRef, locale: Locale): { title: string; ask: string | null; words: string[] } {
  const file = x.file || (x.path ?? "").split(/[\\/]/).pop() || "";
  const own = tr[file];
  const ask = x.first_ask && x.first_ask.trim() ? x.first_ask : null;
  const words = [x.title, ask ?? "", own?.[0] ?? "", own?.[1] ?? ""].filter(Boolean);
  if (locale === "tr" && own) return { title: own[0], ask: own[1] ?? ask, words };
  return { title: x.title, ask, words };
}
